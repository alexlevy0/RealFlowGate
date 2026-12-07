"""Fusionne les transferts collectés et vérifie l'ordre temporel des cas R-FUND-k.

1. Fusion : transfers.csv (USDC reçus par les acheteurs) + transfers_out.csv (USDC envoyés
   par les portefeuilles contrôlés et par les 500 acheteurs les plus signalés) +
   transfers_eth.csv -> transfers_all.csv (dédoublonné sur tx_hash + log_index).

2. Ordre temporel, pour chaque paire (époque, agent, acheteur) classée R-FUND-k au seuil de
   50 % et dont l'acheteur fait partie des 500 suivis :
     - sorties USDC de l'acheteur pendant l'époque (ses paiements) ;
     - financement venu de C reçu AVANT le dernier de ces paiements ;
     - « précède » = le financement reçu avant la première sortie de l'époque couvre
       au moins 50 % de la dépense déclarée par l'API ;
     - « couvre » = à chaque sortie, le cumul des financements reçus jusque-là couvre
       au moins 50 % du cumul des sorties.

Usage : python3 -I replay/loaders/virtuals_timing.py <dossier data virtuals> <dossier out>
"""

import csv
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from virtuals_chain_rules import iso_ts  # noqa: E402


def merge(data):
    seen, n = set(), 0
    out = os.path.join(data, "transfers_all.csv")
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tx_hash", "log_index", "block", "timestamp", "sender", "recipient", "amount", "asset"])
        for name in ("transfers.csv", "transfers_out.csv", "transfers_eth.csv"):
            p = os.path.join(data, name)
            if not os.path.exists(p):
                print("absent :", name)
                continue
            for r in csv.DictReader(open(p)):
                k = (r["tx_hash"], r["log_index"])
                if k in seen:
                    continue
                seen.add(k)
                w.writerow([r[c] for c in ("tx_hash", "log_index", "block", "timestamp", "sender", "recipient", "amount", "asset")])
                n += 1
    print("fusion :", n, "transferts ->", out)
    return out


def main(data, outdir):
    merged = merge(data)
    hits_p = os.path.join(outdir, "virtuals_chain_hits.csv")
    if not os.path.exists(hits_p):
        print("lancer d'abord virtuals_chain_rules.py sur", merged)
        return
    raw = os.path.join(data, "raw")
    eps = {e["epochNumber"]: e for e in json.load(open(os.path.join(raw, "epochs.json")))["data"]}
    top = {l.strip() for l in open(os.path.join(data, "top_buyers.txt")) if l.strip()}
    hits = [r for r in csv.DictReader(open(hits_p)) if float(r["fund_ratio"]) >= 0.5 and r["buyer"] in top]
    ev_tx = {(r["epoch"], r["buyer"]): set(r["evidence"].split()) for r in hits}

    # portefeuilles contrôlés par agent (pour mesurer l'argent renvoyé par l'acheteur)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from virtuals_analyze import load_epoch
    ctrl_of = {}
    for n in eps:
        for a in load_epoch(raw, n).values():
            ctrl_of[(str(n), a["name"])] = ({a["wallet"], a["owner"]} | a["assoc"]) - {""}

    outs = defaultdict(list)  # acheteur -> [(ts, destinataire, montant)]
    ins = defaultdict(list)   # acheteur -> [(ts, tx, montant)]
    for r in csv.DictReader(open(merged)):
        if r["asset"] != "USDC":
            continue
        s, d, ts, a = r["sender"], r["recipient"], int(r["timestamp"]), float(r["amount"])
        if s in top:
            outs[s].append((ts, d, a))
        if d in top:
            ins[d].append((ts, r["tx_hash"], a, s))

    res = []
    for r in hits:
        n, b, spend = int(r["epoch"]), r["buyer"], float(r["spend"])
        start, end = iso_ts(eps[n]["startsAt"]), iso_ts(eps[n]["endsAt"])
        C = ctrl_of.get((r["epoch"], r["agent"]), set())
        pays = sorted((ts, a) for ts, d, a in outs.get(b, []) if start <= ts <= end and d not in C)
        back = sum(a for ts, d, a in outs.get(b, []) if d in C and start - 30 * 86400 <= ts <= end + 7 * 86400)
        # tous les virements directs de C, plus les transactions de preuve (chemins à 2 sauts)
        funds = sorted((ts, a) for ts, tx, a, src in ins.get(b, [])
                       if (src in C or tx in ev_tx[(r["epoch"], b)]) and start - 30 * 86400 <= ts <= end)
        if not pays or not funds:
            res.append(dict(r, timing="aucune sortie observée" if not pays else "pas de financement daté",
                            financed=None, returned_to_agent=round(back, 2)))
            continue
        outflow = sum(a for _, a in pays)
        first_fund, last_pay = funds[0][0], pays[-1][0]
        after_share = sum(a for ts, a in pays if ts >= first_fund) / outflow
        fund_before_last = sum(a for ts, a in funds if ts <= last_pay)
        cover = fund_before_last / outflow
        res.append(dict(r, timing="ok", financed=(after_share >= 0.5 and cover >= 0.5),
                        epoch_outflow=round(outflow, 2), after_first_fund_share=round(after_share, 3),
                        fund_before_last_over_outflow=round(cover, 3), returned_to_agent=round(back, 2)))

    with open(os.path.join(outdir, "virtuals_timing.csv"), "w", newline="") as f:
        cols = ["epoch", "agent", "buyer", "spend", "fund_usdc", "fund_ratio", "fund_hops", "timing", "financed",
                "epoch_outflow", "after_first_fund_share", "fund_before_last_over_outflow", "returned_to_agent", "evidence"]
        w = csv.writer(f)
        w.writerow(cols)
        for x in res:
            w.writerow([x.get(c, "") for c in cols])
    tot = sum(float(x["spend"]) for x in res)
    for label, cond in (("financé avant/pendant", lambda x: x["financed"] is True),
                        ("financement après coup", lambda x: x["financed"] is False),
                        ("non daté", lambda x: x["financed"] is None)):
        sel = [x for x in res if cond(x)]
        sp = sum(float(x["spend"]) for x in sel)
        print(f"{label:24} {len(sel):5} paires  ${sp:>11,.0f}  ({100 * sp / tot if tot else 0:.1f} %)")
    ret = [x for x in res if x["returned_to_agent"] > 0]
    print(f"acheteurs qui renvoient de l'argent à l'agent : {len(ret)} paires, ${sum(x['returned_to_agent'] for x in ret):,.0f} renvoyés")
    print(f"testé : {len(res)} paires, ${tot:,.0f}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
