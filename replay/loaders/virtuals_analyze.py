"""Replay RealFlow Gate sur le Virtuals Revenue Network (5 époques, fév.-mars 2026).

Entrée : le dossier raw produit par virtuals_fetch.py (données de l'API publique
api.virtuals.io utilisée par agdp.io).

Deux niveaux, comme dans le README :
  1. Règle déterministe (attestée par les données de l'API elle-même)
     R-SELF : l'acheteur est le portefeuille de l'agent, son propriétaire, un
              portefeuille associé (sentient, DAO), ou le portefeuille / propriétaire
              d'un autre agent du MÊME propriétaire.
  2. Signaux consultatifs (jamais une preuve, jamais une sanction)
     A-OVERLAP : agents de propriétaires différents dont les ensembles d'acheteurs
                 se recouvrent fortement (Jaccard >= seuil et intersection >= min).
     A-RATIO   : ratio acheteurs uniques / jobs réussis < 0,03 (critère de l'issue #172).
     A-UNIFORM : dépenses quasi uniformes entre acheteurs (coefficient de variation faible).

Les montants versés sont ceux de l'API (part du pool en USDC pour le vendeur, et
estimation de la part acheteurs). Les réclamations on-chain ne sont pas vérifiées.

Usage : python3 -I replay/loaders/virtuals_analyze.py <raw> <out>
"""

import glob
import json
import os
import statistics
import sys
from collections import defaultdict

JACCARD_MIN = 0.5
INTER_MIN = 50
RATIO_MAX = 0.03
CV_MAX = 0.15
SHARED_OWNER_MAX = 10  # au-delà, le « propriétaire » est traité comme une adresse de plateforme : pas de frères


def low(x):
    return (x or "").strip().lower()


class DSU:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def load_epoch(raw, n):
    ranking = [a for a in json.load(open(os.path.join(raw, f"ranking_{n}.json")))["data"]
               if (a.get("prizePoolPercentage") or 0) > 0]
    agents = {}
    for a in ranking:
        aid = a["agentId"]
        pages = sorted(glob.glob(os.path.join(raw, "buyers", f"e{n}_a{aid}_p*.json")),
                       key=lambda p: int(p.rsplit("_p", 1)[1].split(".")[0]))
        buyers, total_pool, seller_amt, listed_total = {}, None, 0.0, None
        for p in pages:
            d = json.load(open(p))
            dd = d.get("data") or {}
            total_pool = dd.get("totalPoolValue", total_pool)
            seller_amt = (dd.get("sellerDistribution") or {}).get("amount", seller_amt)
            listed_total = ((d.get("meta") or {}).get("pagination") or {}).get("total", listed_total)
            for b in dd.get("buyerLeaderboard") or []:
                w = low(b["walletAddress"])
                buyers[w] = buyers.get(w, 0.0) + float(b.get("spendAmount") or 0)
        v = a.get("virtual") or {}
        agents[aid] = {
            "id": aid, "name": a.get("agentName"), "wallet": low(a.get("agentWalletAddress")),
            "owner": low(a.get("ownerAddress")), "pct": a["prizePoolPercentage"],
            "revenue": a.get("totalRevenue") or 0.0, "jobs": a.get("successfulJobCount") or 0,
            "unique_buyers": a.get("uniqueBuyerCount") or 0,
            "assoc": {low(v.get("sentientWalletAddress")), low(v.get("daoAddress")), low(v.get("walletAddress"))} - {""},
            "pool_value": total_pool or 0.0, "seller_usdc": seller_amt or 0.0,
            "buyers": buyers, "buyers_listed": listed_total or 0, "pages": len(pages),
        }
    return agents


def analyze(raw, n, ep):
    agents = load_epoch(raw, n)
    pool = ep["finalizationStepData"]["CALC_PRIZE_POOL"]["totalPrizePoolUsdc"]

    by_owner = defaultdict(set)
    for a in agents.values():
        if a["owner"]:
            by_owner[a["owner"]].add(a["id"])
    shared_owners = {o for o, s in by_owner.items() if len(s) > SHARED_OWNER_MAX}
    for o in shared_owners:
        del by_owner[o]

    # 1. R-SELF (déterministe)
    self_rows = []
    for a in agents.values():
        controlled = {a["wallet"]} | a["assoc"] | ({a["owner"]} if a["owner"] not in shared_owners else set())
        for sib in by_owner.get(a["owner"], ()):
            s = agents[sib]
            controlled |= {s["wallet"], s["owner"]} | s["assoc"]
        controlled -= {""}
        for w, spend in a["buyers"].items():
            if w in controlled:
                self_rows.append({"agent": a["name"], "agent_id": a["id"], "buyer": w, "spend": spend})
    self_spend_by_agent = defaultdict(float)
    for r in self_rows:
        self_spend_by_agent[r["agent_id"]] += r["spend"]

    # 2a. A-OVERLAP (consultatif) : grappes d'agents de propriétaires différents
    dsu = DSU()
    ids = [a for a in agents if len(agents[a]["buyers"]) >= INTER_MIN]
    inv = defaultdict(set)
    for aid in ids:
        for w in agents[aid]["buyers"]:
            inv[w].add(aid)
    inter = defaultdict(int)
    for w, s in inv.items():
        if len(s) > 60:      # portefeuille présent chez beaucoup d'agents : compté via A-REUSE, ignoré ici
            continue
        s = sorted(s)
        for i in range(len(s)):
            for j in range(i + 1, len(s)):
                inter[(s[i], s[j])] += 1
    pairs = []
    for (x, y), k in inter.items():
        if k < INTER_MIN:
            continue
        bx, by = len(agents[x]["buyers"]), len(agents[y]["buyers"])
        jac = k / (bx + by - k)
        if jac >= JACCARD_MIN:
            pairs.append((x, y, k, round(jac, 3)))
            dsu.union(x, y)
    clusters = defaultdict(set)
    for x, y, _, _ in pairs:
        clusters[dsu.find(x)].add(x)
        clusters[dsu.find(y)].add(y)
    cluster_list = []
    for members in clusters.values():
        owners = {agents[m]["owner"] for m in members}
        pct = sum(agents[m]["pct"] for m in members)
        union_buyers = set().union(*(agents[m]["buyers"] for m in members))
        cluster_list.append({
            "agents": sorted(agents[m]["name"] or str(m) for m in members),
            "agent_count": len(members), "owner_count": len(owners), "owners": sorted(owners),
            "pool_share_pct": round(pct, 3), "pool_usd": round(pool * pct / 100, 2),
            "distinct_buyers": len(union_buyers),
            "buyer_slots": sum(len(agents[m]["buyers"]) for m in members),
        })
    cluster_list.sort(key=lambda c: -c["pool_usd"])

    # 2b. A-RATIO et A-UNIFORM (consultatifs)
    flags = {}
    for a in agents.values():
        f = []
        if a["jobs"] and a["unique_buyers"] / a["jobs"] < RATIO_MAX:
            f.append("A-RATIO")
        sp = [s for s in a["buyers"].values() if s > 0]
        if len(sp) >= 20:
            m = statistics.mean(sp)
            if m > 0 and statistics.pstdev(sp) / m < CV_MAX:
                f.append("A-UNIFORM")
        flags[a["id"]] = f

    # 2c. A-REUSE : portefeuilles qui achètent chez beaucoup d'agents
    reuse = sorted(((w, len(s)) for w, s in inv.items()), key=lambda t: -t[1])[:20]

    in_cluster = set().union(*clusters.values()) if clusters else set()
    per_agent = []
    for a in sorted(agents.values(), key=lambda a: -a["pct"]):
        spend_total = sum(a["buyers"].values())
        per_agent.append({
            "rank_pct": a["pct"], "agent": a["name"], "agent_id": a["id"], "owner": a["owner"],
            "pool_usd": round(pool * a["pct"] / 100, 2), "revenue": a["revenue"], "jobs": a["jobs"],
            "unique_buyers": a["unique_buyers"], "buyers_listed": a["buyers_listed"],
            "self_spend": round(self_spend_by_agent.get(a["id"], 0.0), 2),
            "self_share": round(self_spend_by_agent.get(a["id"], 0.0) / spend_total, 4) if spend_total else 0.0,
            "advisory": flags[a["id"]] + (["A-OVERLAP"] if a["id"] in in_cluster else []),
        })

    self_pool = sum(pool * agents[aid]["pct"] / 100 * (s / sum(agents[aid]["buyers"].values()))
                    for aid, s in self_spend_by_agent.items() if sum(agents[aid]["buyers"].values()) > 0)
    adv_any = [p for p in per_agent if p["advisory"]]
    return {
        "epoch": n, "starts": ep["startsAt"], "ends": ep["endsAt"], "pool_usd": round(pool, 2),
        "agents_paid": len(agents), "shared_owners_ignored": sorted(shared_owners), "buyer_rows": sum(len(a["buyers"]) for a in agents.values()),
        "buyer_rows_expected": sum(a["buyers_listed"] for a in agents.values()),
        "deterministic": {
            "R-SELF_rows": len(self_rows), "R-SELF_spend": round(sum(r["spend"] for r in self_rows), 2),
            "R-SELF_agents": len(self_spend_by_agent),
            "R-SELF_pool_usd_prorata": round(self_pool, 2),
            "examples": sorted(self_rows, key=lambda r: -r["spend"])[:15],
        },
        "advisory": {
            "overlap_pairs": len(pairs), "clusters": cluster_list[:15],
            "cluster_pool_usd": round(sum(c["pool_usd"] for c in cluster_list), 2),
            "cluster_pool_pct": round(sum(c["pool_share_pct"] for c in cluster_list), 2),
            "multi_owner_cluster_pool_usd": round(sum(c["pool_usd"] for c in cluster_list if c["owner_count"] > 1), 2),
            "ratio_flag_pool_usd": round(sum(p["pool_usd"] for p in per_agent if "A-RATIO" in p["advisory"]), 2),
            "uniform_flag_pool_usd": round(sum(p["pool_usd"] for p in per_agent if "A-UNIFORM" in p["advisory"]), 2),
            "any_flag_pool_usd": round(sum(p["pool_usd"] for p in adv_any), 2),
            "top_reused_wallets": reuse,
        },
        "top_agents": per_agent[:30],
    }


def main(raw, out):
    os.makedirs(out, exist_ok=True)
    eps = {e["epochNumber"]: e for e in json.load(open(os.path.join(raw, "epochs.json")))["data"]}
    res = [analyze(raw, n, eps[n]) for n in sorted(eps)]
    json.dump(res, open(os.path.join(out, "virtuals_replay.json"), "w"), indent=1, ensure_ascii=False)
    tot = sum(r["pool_usd"] for r in res)
    print(f"Pool total ${tot:,.0f}")
    for r in res:
        d, a = r["deterministic"], r["advisory"]
        print(f"E{r['epoch']} pool ${r['pool_usd']:,.0f} agents {r['agents_paid']} buyers {r['buyer_rows']}/{r['buyer_rows_expected']} | "
              f"R-SELF {d['R-SELF_rows']} rows ${d['R-SELF_spend']:,.0f} spend, ~${d['R-SELF_pool_usd_prorata']:,.0f} pool | "
              f"clusters ${a['cluster_pool_usd']:,.0f} ({a['cluster_pool_pct']}%), multi-owner ${a['multi_owner_cluster_pool_usd']:,.0f} | "
              f"ratio ${a['ratio_flag_pool_usd']:,.0f} uniform ${a['uniform_flag_pool_usd']:,.0f} any ${a['any_flag_pool_usd']:,.0f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
