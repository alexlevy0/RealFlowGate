"""Collecte les listes d'acheteurs de chaque agent payé, pour les 5 époques
du Virtuals Revenue Network, via l'API publique utilisée par agdp.io.

Reprise possible : les pages déjà téléchargées sont sautées.
Usage : python3 -I replay/loaders/virtuals_fetch.py <dossier raw>
"""

import json
import os
import subprocess
import sys
import time

API = "https://api.virtuals.io/api/agdp-leaderboard-epochs"
DELAY = 0.45


def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return json.load(open(path))
    for attempt in range(5):
        r = subprocess.run(["curl", "-s", "-m", "60", "-w", "\n%{http_code}", url], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        if code == "200":
            with open(path, "w") as f:
                f.write(body)
            time.sleep(DELAY)
            return json.loads(body)
        time.sleep(5 * (attempt + 1))
    print("ECHEC", url, code, file=sys.stderr)
    return None


def main(raw):
    os.makedirs(os.path.join(raw, "buyers"), exist_ok=True)
    done = 0
    for n in range(1, 6):
        agents = [x for x in json.load(open(os.path.join(raw, f"ranking_{n}.json")))["data"]
                  if (x.get("prizePoolPercentage") or 0) > 0]
        for a in agents:
            aid = a["agentId"]
            page = 1
            while True:
                path = os.path.join(raw, "buyers", f"e{n}_a{aid}_p{page}.json")
                url = (f"{API}/{n}/estimated-rewards-distribution?agentId={aid}"
                       f"&pagination%5Bpage%5D={page}&pagination%5BpageSize%5D=100")
                d = get(url, path)
                done += 1
                if not d:
                    break
                pc = (d.get("meta") or {}).get("pagination", {}).get("pageCount", 1)
                if page >= pc:
                    break
                page += 1
            if done % 200 < 2:
                print(f"E{n} agent {aid} — {done} pages", flush=True)
    print("FIN", done, "pages", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
