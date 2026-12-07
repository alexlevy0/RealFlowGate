"""RealFlow Gate — moteur de replay des règles déterministes (prototype).

Lit des flux normalisés (CSV), applique les règles v1 et produit, pour chaque
flux, un verdict avec les preuves (hashes de transactions) qui permettent à
n'importe qui de refaire le calcul.

Aucune dépendance hors bibliothèque standard Python 3.9.

Fichiers d'entrée (dossier --data) :
  payments.csv   tx_hash,block,timestamp,payer,payee,amount           (flux récompensés)
  transfers.csv  tx_hash,block,timestamp,sender,recipient,amount      (graphe de financement, optionnel)
  deployers.csv  address,deployer                                     (optionnel)
  jobs.csv       job_id,tx_hash,timestamp,client,provider,evaluator,budget,status  (ERC-8183, optionnel)

Les montants sont en unités entières du jeton (ex. USDC à 6 décimales) ou en
décimal : ils ne sont comparés qu'entre eux et au plancher R-DUST.
"""

import csv
import hashlib
import os
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class Params:
    k_hops: int = 2                 # R-FUND-k / R-LOOP : nombre de sauts maximum
    fund_window_s: int = 30 * 86400  # R-FUND-k : financement dans les N secondes avant le paiement
    loop_window_s: int = 7 * 86400   # R-LOOP : retour de l'argent dans les N secondes après
    dust_floor: float = 0.0          # R-DUST : montant minimum (0 = règle désactivée)
    rules_version: str = "v1-proto"


@dataclass
class Flow:
    flow_id: str
    kind: str          # "payment" ou "job"
    tx_hash: str
    timestamp: int
    payer: str         # payeur, ou client du job
    payee: str         # bénéficiaire, ou prestataire du job
    amount: float
    evaluator: str = ""
    status: str = ""


@dataclass
class Verdict:
    flow: Flow
    excluded: bool = False
    hits: List[Tuple[str, List[str]]] = field(default_factory=list)  # (règle, preuves)


def _addr(x: str) -> str:
    return (x or "").strip().lower()


def _num(x: str) -> float:
    x = (x or "").strip()
    return float(x) if x else 0.0


def _read(path: str) -> List[dict]:
    if not os.path.exists(path):
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


class Graph:
    """Graphe des transferts entrants/sortants, trié par horodatage."""

    def __init__(self, transfers: List[dict]):
        self.incoming: Dict[str, List[Tuple[int, str, str]]] = defaultdict(list)  # dst -> (ts, src, tx)
        self.outgoing: Dict[str, List[Tuple[int, str, str]]] = defaultdict(list)  # src -> (ts, dst, tx)
        for t in transfers:
            s, r, ts, tx = _addr(t["sender"]), _addr(t["recipient"]), int(t["timestamp"]), t["tx_hash"]
            if not s or not r or s == r:
                continue
            self.incoming[r].append((ts, s, tx))
            self.outgoing[s].append((ts, r, tx))
        for d in (self.incoming, self.outgoing):
            for k in d:
                d[k].sort()

    def path_back(self, start: str, target: set, t_max: int, t_min: int, k: int) -> Optional[List[str]]:
        """Cherche un financement target -> ... -> start, chaque saut antérieur au suivant,
        dans [t_min, t_max], en k sauts au plus. Renvoie les hashes du chemin."""
        frontier = [(start, t_max, [])]
        seen = {start}
        for _ in range(k):
            nxt = []
            for node, t_lim, path in frontier:
                for ts, src, tx in self.incoming.get(node, []):
                    if ts > t_lim or ts < t_min:
                        continue
                    p = [tx] + path
                    if src in target:
                        return p
                    if src not in seen:
                        seen.add(src)
                        nxt.append((src, ts, p))
            frontier = nxt
        return None

    def path_forward(self, start: str, target: set, t_min: int, t_max: int, k: int) -> Optional[List[str]]:
        """Cherche start -> ... -> target, chaque saut postérieur au précédent, dans [t_min, t_max]."""
        frontier = [(start, t_min, [])]
        seen = {start}
        for _ in range(k):
            nxt = []
            for node, t_lim, path in frontier:
                for ts, dst, tx in self.outgoing.get(node, []):
                    if ts < t_lim or ts > t_max:
                        continue
                    p = path + [tx]
                    if dst in target:
                        return p
                    if dst not in seen:
                        seen.add(dst)
                        nxt.append((dst, ts, p))
            frontier = nxt
        return None


def load_flows(data_dir: str) -> List[Flow]:
    flows = []
    for r in _read(os.path.join(data_dir, "payments.csv")):
        flows.append(Flow("pay:" + r["tx_hash"] + ":" + r.get("log_index", "0"), "payment", r["tx_hash"],
                          int(r["timestamp"]), _addr(r["payer"]), _addr(r["payee"]), _num(r["amount"])))
    for r in _read(os.path.join(data_dir, "jobs.csv")):
        flows.append(Flow("job:" + r["job_id"], "job", r["tx_hash"], int(r["timestamp"]),
                          _addr(r["client"]), _addr(r["provider"]), _num(r["budget"]),
                          evaluator=_addr(r.get("evaluator", "")), status=(r.get("status") or "").strip().lower()))
    return flows


def evaluate(data_dir: str, p: Params) -> List[Verdict]:
    flows = load_flows(data_dir)
    graph = Graph(_read(os.path.join(data_dir, "transfers.csv")))
    deployer = {_addr(r["address"]): _addr(r["deployer"]) for r in _read(os.path.join(data_dir, "deployers.csv"))}

    out = []
    for f in flows:
        v = Verdict(f)
        payer, payee = f.payer, f.payee

        # R-SELF : payeur = bénéficiaire, ou même déployeur
        if payer and payer == payee:
            v.hits.append(("R-SELF", [f.tx_hash]))
        elif payer in deployer and deployer.get(payer) and deployer.get(payer) == deployer.get(payee):
            v.hits.append(("R-SELF", [f.tx_hash, "deployer:" + deployer[payer]]))

        # R-SELF-EVAL : job ERC-8183 dont l'évaluateur est le client
        if f.kind == "job" and f.evaluator and f.evaluator == payer:
            v.hits.append(("R-SELF-EVAL", [f.tx_hash]))

        # R-ZERO : job terminé sans budget
        if f.kind == "job" and f.status in ("completed", "complete", "done") and f.amount == 0:
            v.hits.append(("R-ZERO", [f.tx_hash]))

        # R-DUST : montant sous le plancher du programme
        if p.dust_floor > 0 and f.amount < p.dust_floor:
            v.hits.append(("R-DUST", [f.tx_hash]))

        if payer and payee and payer != payee:
            # R-FUND-k : le payeur a été financé par le bénéficiaire (k sauts, fenêtre)
            path = graph.path_back(payer, {payee}, f.timestamp, f.timestamp - p.fund_window_s, p.k_hops)
            if path:
                v.hits.append(("R-FUND-k", path + [f.tx_hash]))
            # R-LOOP : l'argent revient au payeur depuis le bénéficiaire (k sauts, fenêtre)
            path = graph.path_forward(payee, {payer}, f.timestamp, f.timestamp + p.loop_window_s, p.k_hops)
            if path:
                v.hits.append(("R-LOOP", [f.tx_hash] + path))

        v.excluded = bool(v.hits)
        out.append(v)
    return out


def exclusion_root(verdicts: List[Verdict]) -> str:
    """Racine de Merkle (SHA-256, feuilles triées) des flux exclus.
    Prototype : la version on-chain utilisera keccak256."""
    leaves = sorted(hashlib.sha256(v.flow.flow_id.encode()).digest() for v in verdicts if v.excluded)
    if not leaves:
        return "0x" + "00" * 32
    level = leaves
    while len(level) > 1:
        if len(level) % 2:
            level = level + [level[-1]]
        level = [hashlib.sha256(min(a, b) + max(a, b)).digest() for a, b in zip(level[::2], level[1::2])]
    return "0x" + level[0].hex()
