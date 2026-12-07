"""Accès minimal à Envio HyperSync (Base) en bibliothèque standard + curl.

Le jeton est lu dans ~/.config/realflowgate/envio.token et n'est jamais affiché.
"""

import json
import os
import subprocess
import tempfile
import time

URL = "https://base.hypersync.xyz/query"
TOKEN_PATH = os.path.expanduser("~/.config/realflowgate/envio.token")


def _token():
    with open(TOKEN_PATH) as f:
        return f.read().strip()


def query(body, retries=6):
    """Envoie une requête HyperSync ; le jeton passe par un fichier d'en-tête temporaire
    pour ne pas apparaître dans la ligne de commande."""
    fd, hdr = tempfile.mkstemp(prefix=".hdr-", dir=os.path.dirname(TOKEN_PATH))
    os.chmod(hdr, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("Authorization: Bearer " + _token() + "\n")
    try:
        for attempt in range(retries):
            r = subprocess.run(["curl", "-s", "-m", "120", "-X", "POST", URL, "-H", "@" + hdr,
                                "-H", "content-type: application/json", "--data-binary", "@-",
                                "-w", "\n%{http_code}"],
                               input=json.dumps(body), capture_output=True, text=True)
            out, _, code = r.stdout.rpartition("\n")
            if code == "200":
                return json.loads(out)
            time.sleep(3 * (attempt + 1))
        raise RuntimeError("HyperSync HTTP " + code + " " + out[:200])
    finally:
        if os.path.exists(hdr):
            os.remove(hdr)


def _int(x):
    return int(x, 16) if isinstance(x, str) and x.startswith("0x") else int(x)


def block_ts(n):
    d = query({"from_block": n, "to_block": n + 1, "include_all_blocks": True,
               "field_selection": {"block": ["number", "timestamp"]}})
    for batch in d["data"]:
        for b in batch.get("blocks", []):
            if _int(b["number"]) == n:
                return _int(b["timestamp"])
    raise RuntimeError("bloc introuvable %d" % n)


def block_at(ts, lo=0, hi=None):
    """Premier bloc dont l'horodatage est >= ts (recherche dichotomique)."""
    if hi is None:
        hi = query({"from_block": 0, "to_block": 1, "field_selection": {"block": ["number"]}})["archive_height"] - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if block_ts(mid) < ts:
            lo = mid + 1
        else:
            hi = mid
    return lo


def stream(body, from_block, to_block):
    """Itère sur les lots d'une requête paginée par next_block."""
    cur = from_block
    while cur < to_block:
        b = dict(body, from_block=cur, to_block=to_block)
        d = query(b)
        for batch in d.get("data", []):
            yield batch
        nb = d.get("next_block", to_block)
        if nb <= cur:
            break
        cur = nb
