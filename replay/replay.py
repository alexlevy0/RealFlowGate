"""Lance le replay et écrit les résultats.

Usage :
  python3 -I replay/replay.py --data <dossier> --out <dossier> [--k 2] [--fund-days 30]
                              [--loop-days 7] [--dust 0] [--budget 100000]

--budget : si le programme répartit un budget au prorata du volume par
bénéficiaire, calcule combien serait allé au wash prouvable (contrefactuel).
"""

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rules import Params, evaluate, exclusion_root  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=2)
    ap.add_argument("--fund-days", type=float, default=30)
    ap.add_argument("--loop-days", type=float, default=7)
    ap.add_argument("--dust", type=float, default=0.0)
    ap.add_argument("--budget", type=float, default=0.0)
    a = ap.parse_args()

    p = Params(k_hops=a.k, fund_window_s=int(a.fund_days * 86400),
               loop_window_s=int(a.loop_days * 86400), dust_floor=a.dust)
    verdicts = evaluate(a.data, p)
    os.makedirs(a.out, exist_ok=True)

    with open(os.path.join(a.out, "verdicts.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["flow_id", "kind", "tx_hash", "timestamp", "payer", "payee", "amount", "excluded", "rules", "evidence"])
        for v in verdicts:
            w.writerow([v.flow.flow_id, v.flow.kind, v.flow.tx_hash, v.flow.timestamp, v.flow.payer, v.flow.payee,
                        v.flow.amount, int(v.excluded), "|".join(r for r, _ in v.hits),
                        " ; ".join(r + ":" + ",".join(ev) for r, ev in v.hits)])

    total_n = len(verdicts)
    total_amt = sum(v.flow.amount for v in verdicts)
    exc = [v for v in verdicts if v.excluded]
    exc_amt = sum(v.flow.amount for v in exc)
    by_rule_n, by_rule_amt = Counter(), Counter()
    for v in exc:
        for r, _ in v.hits:
            by_rule_n[r] += 1
            by_rule_amt[r] += v.flow.amount

    # Par bénéficiaire : volume brut, volume exclu
    gross, washed = defaultdict(float), defaultdict(float)
    for v in verdicts:
        gross[v.flow.payee] += v.flow.amount
        if v.excluded:
            washed[v.flow.payee] += v.flow.amount
    top = sorted(gross, key=lambda b: washed[b], reverse=True)[:25]

    summary = {
        "rules_version": p.rules_version,
        "params": {"k_hops": p.k_hops, "fund_window_days": a.fund_days, "loop_window_days": a.loop_days,
                   "dust_floor": p.dust_floor},
        "flows": total_n, "volume": total_amt,
        "excluded_flows": len(exc), "excluded_volume": exc_amt,
        "excluded_share_by_volume": (exc_amt / total_amt) if total_amt else 0.0,
        "by_rule": {r: {"flows": by_rule_n[r], "volume": by_rule_amt[r]} for r in sorted(by_rule_n)},
        "exclusion_root": exclusion_root(verdicts),
        "top_beneficiaries_by_excluded_volume": [
            {"payee": b, "gross": gross[b], "excluded": washed[b],
             "excluded_share": washed[b] / gross[b] if gross[b] else 0.0} for b in top if washed[b] > 0],
    }

    if a.budget > 0 and total_amt > 0:
        clean_total = total_amt - exc_amt
        overpaid = 0.0
        for b in gross:
            paid_gross = a.budget * gross[b] / total_amt
            paid_clean = a.budget * (gross[b] - washed[b]) / clean_total if clean_total else 0.0
            overpaid += max(0.0, paid_gross - paid_clean)
        summary["counterfactual"] = {
            "budget": a.budget,
            "note": "Répartition au prorata du volume. 'misallocated' = somme des parts versées en trop aux bénéficiaires "
                    "dont du volume est exclu, qui irait aux autres si l'on retirait le wash prouvable.",
            "misallocated": overpaid,
        }

    with open(os.path.join(a.out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(json.dumps({k: summary[k] for k in ("flows", "volume", "excluded_flows", "excluded_volume",
                                                "excluded_share_by_volume", "by_rule", "exclusion_root")},
                     indent=2, ensure_ascii=False))
    if "counterfactual" in summary:
        print("misallocated:", round(summary["counterfactual"]["misallocated"], 2))


if __name__ == "__main__":
    main()
