# RealFlow Gate

🇬🇧 English · [🇫🇷 Français](README.md)

**A public, verifiable and contestable anti-wash filter for incentive programs: only real flows get rewarded.**

> Incentive programs (foundations, DAO treasuries, grant councils, agent marketplaces) pay for "activity" or "volume". Much of that activity is manufactured: someone pays themselves, cycles money in loops, or evaluates their own work. Today's anti-fraud tools keep their rules secret. RealFlow Gate publishes rules that **anyone can replay**, lets **anyone challenge** a verdict, and gets paid **only on the money it saves**.

**Status:** design. No code yet.
**License:** Apache 2.0
**Language:** this is the English version. The French version is [README.md](README.md).

---

## Contents

1. [In one minute](#1-in-one-minute)
2. [The problem](#2-the-problem)
3. [The solution](#3-the-solution)
4. [Architecture](#4-architecture)
5. [The life of an epoch](#5-the-life-of-an-epoch)
6. [The rule catalog](#6-the-rule-catalog)
7. [The challenge game](#7-the-challenge-game)
8. [Data sources](#8-data-sources)
9. [Integration with distributors](#9-integration-with-distributors)
10. [Business model](#10-business-model)
11. [Why a hyperstructure](#11-why-a-hyperstructure)
12. [Landscape and competition](#12-landscape-and-competition)
13. [Limits and threat model](#13-limits-and-threat-model)
14. [Legal and privacy](#14-legal-and-privacy)
15. [Roadmap](#15-roadmap)
16. [Success and stop criteria](#16-success-and-stop-criteria)
17. [What RealFlow Gate is not](#17-what-realflow-gate-is-not)
18. [Glossary](#18-glossary)
19. [Contributing](#19-contributing)

---

## 1. In one minute

**Example.** A foundation distributes $100,000 a month to the AI agents that generate the most payments. Someone creates ten wallets, funds them from the same account, and has them pay each other. On the dashboard, they look like the top agent and collect a large share of the reward.

**With RealFlow Gate:**

1. The foundation picks a set of public rules (for example: "a payment does not count if the payer was funded by the payee").
2. Each period, a *scorer* applies those rules and publishes the list of excluded flows as a fingerprint (a Merkle root).
3. During a challenge window, **anyone** can replay a rule and prove a mistake. A faulty scorer gets its bond slashed.
4. The reward distributor (Merkl, Brevis, Hedgey…) applies the exclusion list before paying out.
5. RealFlow Gate earns a percentage **of the amounts that were not paid to wash activity**. If it saves nothing, it earns nothing.

```mermaid
flowchart LR
    F["🏦 Funder<br/>foundation, DAO,<br/>grant council"] -->|"picks rules"| R["📜 Public rules<br/>versioned"]
    D[("⛓️ On-chain data<br/>x402, ERC-8183,<br/>ERC-8004")] --> S["🧮 Bonded scorer"]
    R --> S
    S -->|"publishes"| X["🌳 Exclusion root"]
    X --> C{"⚖️ Challenge<br/>window"}
    C -->|"no proven error"| G["✅ Final root"]
    C -->|"error proven"| P["💸 Scorer's bond<br/>→ challenger"]
    G --> M["📤 Distributor<br/>Merkl, Brevis…"]
    M -->|"pays only<br/>real flows"| U["🤖 Honest participants"]
```

---

## 2. The problem

### 2.1 Incentive programs pay for fake activity

AI-agent and on-chain payment ecosystems distribute incentives based on activity: number of transactions, volume paid, jobs completed. That activity is **cheap to fake**.

Orders of magnitude found in our preliminary research (December 2026, to be re-verified):

| Finding | Source |
|---|---|
| ~21% of x402 settlements on Base are fake, and ~64% stay inside a cluster of linked addresses | arXiv 2607.12575 |
| Of ~$44M of x402 volume studied, only ~$187k provably reaches an identified service | arXiv 2607.12575 |
| 94.85% of completed ERC-8183 job volume (AgenticCommerceV3 contract on Base) is evaluated by the client itself | Ethereum Magicians, ERC-8183 thread, post #494 |
| Only ~0.13–0.15% of ERC-8004 reviews on Base are preceded by a payment from the reviewer to the agent | AgenticFinanceGraph, monthly measurements |
| 59–91% of ERC-8004 reviewers show coordinated Sybil behavior, depending on the chain | Xiong et al., arXiv 2606.26028 |
| A public Virtuals ACP issue (#172) reports that an incentive pool of about $163k rewards wash activity | Virtuals GitHub |

### 2.2 Who loses money

```mermaid
flowchart TB
    W["🎭 Wash trading<br/>self-payments, loops,<br/>self-evaluation"] --> L1["🏦 Funders<br/>budget paid to fake flows"]
    W --> L2["🤖 Honest participants<br/>their share is diluted"]
    W --> L3["📊 Investors, analysts<br/>market size overstated"]
    W --> L4["🧭 ERC-8004 reputation<br/>polluted at the source"]
```

### 2.3 Why current tools fall short

- **Secret rules.** Distributors and anti-fraud providers (Merkl, Fuul, Chaos Labs…) apply filters whose formula is not published. A funder can neither verify nor challenge them.
- **No incentive to find mistakes.** Where a dispute mechanism exists, it refunds at best; it does not pay the people who find the fraud.
- **No link to reputation.** Filtered flows do not feed agent reputation registries (ERC-8004, ERC-8505), which stay polluted.

---

## 3. The solution

RealFlow Gate combines four parts:

| Part | Role |
|---|---|
| **A rule registry** | Immutable, versioned anti-wash rules, addressed by their hash. Each rule is **deterministic**: anyone gets the same result from the same data. |
| **Bonded scorers** | They apply a program's rules and publish an exclusion root every epoch. They post a bond. |
| **A challenge game** | During a window, anyone can prove that an exclusion (or an inclusion) is wrong by replaying the rule. The winner takes the scorer's bond. |
| **A distributor adapter** | Existing reward distributors read the final root as a filter. RealFlow Gate never holds the funds. |

**Guiding principle: separate what is provable from what is an opinion.**

- **Provable** rules (the payer was funded by the payee, money returns to where it started…) belong to the challenge game and can lead to penalties.
- **Statistical** signals (cluster score, suspicious behavior) stay **advisory**: they are published and can be appealed, but they never trigger an automatic penalty.

---

## 4. Architecture

```mermaid
flowchart TB
    subgraph OFF["Off-chain"]
        IDX["📥 Indexer<br/>x402 payments, ERC-8183 jobs,<br/>ERC-8004 / 8478 registries"]
        RUN["⚙️ Rule engine<br/>deterministic WASM runner"]
        ADV["📈 Advisory analytics<br/>funding graph, clusters"]
        IDX --> RUN
        IDX --> ADV
    end

    subgraph ON["On-chain (immutable, no admin)"]
        REG["📜 RuleRegistry<br/>rules by hash"]
        PRG["🗂️ ProgramRegistry<br/>rules chosen per program"]
        EPO["🌳 EpochRoots<br/>exclusion roots"]
        DIS["⚖️ DisputeGame<br/>bonds and challenges"]
        SPL["💰 FeeSplitter<br/>fee distribution"]
        REG --> PRG
        PRG --> EPO
        EPO --> DIS
        DIS --> SPL
    end

    RUN -->|"root + bond"| EPO
    RUN -->|"proof of error"| DIS
    ADV -.->|"advisory report<br/>(never a penalty)"| PRG

    EPO --> ADP["🔌 Adapters<br/>Merkl, Brevis, Hedgey,<br/>generic Merkle distributor"]
    SPL --> FE["🧑‍💻 Integrators / front-ends<br/>(builder fee)"]
    ADP --> ERC["🧭 Validated flows → ERC-8004 / ERC-8505"]
```

### Planned contracts

| Contract | Responsibility |
|---|---|
| `RuleRegistry` | Registers each rule by the hash of its WASM code and specification. A rule can never be changed; a new version is a new rule. |
| `ProgramRegistry` | A funder declares a program: chosen rules, epoch length, challenge window, minimum bond, fee rate. |
| `EpochRoots` | Receives the exclusion roots published by scorers, with their bond. |
| `DisputeGame` | Receives challenges, checks the proof (replaying the rule on committed data) and decides. |
| `FeeSplitter` | Splits fees according to shares fixed in the code: scorers, challengers, the integrator who brought the program, reserve. |

---

## 5. The life of an epoch

```mermaid
sequenceDiagram
    autonumber
    participant F as Funder
    participant P as ProgramRegistry
    participant S as Scorer
    participant E as EpochRoots
    participant C as Challenger
    participant D as DisputeGame
    participant M as Distributor (Merkl…)

    F->>P: Declares the program (rules, window, bond, rate)
    Note over S: End of epoch: flows indexed
    S->>S: Applies the rules (WASM runner)
    S->>E: Publishes the exclusion root + bond
    Note over E,C: Challenge window open
    C->>C: Replays a rule on one leaf
    alt Error found
        C->>D: Submits the proof + small bond
        D->>D: Checks the replay
        D-->>C: Scorer's bond + reward
        D->>E: Invalidates the root, another scorer republishes
    else No valid challenge
        E->>E: The root becomes final
    end
    E->>M: Final root read as a filter
    M->>M: Computes rewards without excluded flows
    M-->>F: Report: amount withheld
    F->>F: Fee = % of the amount withheld
```

---

## 6. The rule catalog

Version 1 rules are chosen because they are **provable with inclusion proofs** on public data. Each one gives the same result for everyone.

| Identifier | Rule | What it catches |
|---|---|---|
| `R-SELF` | Payer = payee, or same deployer | Direct self-payment |
| `R-FUND-k` | The payer was funded by the payee, within *k* hops, inside a time window | Fake customers funded by the seller |
| `R-LOOP` | Money returns to the payer within a given window | Circular flows |
| `R-SELF-EVAL` | ERC-8183 job where the evaluator is the client | Self-approved jobs |
| `R-PAYEE` | The payment recipient does not match the agent's verified wallet (ERC-8478) | Payments redirected away from the agent, fake services |
| `R-ZERO` | Job completed without funding (zero budget) | Track records inflated at no cost |
| `R-DUST` | Amount below a floor set by the program | Inflation through micro-transactions |

```mermaid
flowchart TB
    T["A flow<br/>(payment or job)"] --> Q1{"R-SELF<br/>payer = payee?"}
    Q1 -- yes --> EX["❌ Excluded"]
    Q1 -- no --> Q2{"R-FUND-k<br/>payer funded<br/>by the payee?"}
    Q2 -- yes --> EX
    Q2 -- no --> Q3{"R-LOOP<br/>money comes back?"}
    Q3 -- yes --> EX
    Q3 -- no --> Q4{"R-SELF-EVAL<br/>evaluator = client?"}
    Q4 -- yes --> EX
    Q4 -- no --> Q5{"R-PAYEE / R-ZERO / R-DUST"}
    Q5 -- fail --> EX
    Q5 -- ok --> IN["✅ Counted"]
    IN -.-> ADV["📈 Advisory signal<br/>(cluster, behavior)<br/>published, never penalized"]
```

**Requirements for a rule to enter the catalog:**

- is deterministic and replayable in the WASM runner;
- uses only public, committed data (blocks, logs, storage);
- ships with "must exclude" and "must keep" test cases;
- documents what it does **not** prove;
- is proposed in parallel as a testable anti-collusion profile for ERC-8505, which asks for exactly this kind of rule.

---

## 7. The challenge game

```mermaid
stateDiagram-v2
    [*] --> Published: scorer publishes root + bond
    Published --> Challenged: a challenger proves an error
    Published --> Final: window expired with no valid challenge
    Challenged --> Invalidated: valid proof
    Challenged --> Published: invalid proof (challenger loses its bond)
    Invalidated --> Published: another scorer republishes
    Final --> [*]
```

**Incentives:**

| Actor | Gains | Loses |
|---|---|---|
| Honest scorer | A share of the fees | Nothing |
| Faulty scorer | — | Its bond, slashed and paid to the challenger |
| Challenger who is right | The scorer's bond + a reward from the fees | — |
| Challenger who is wrong | — | Its small bond (anti-spam) |

**What stays out of the game:** statistical signals and service availability probes. They cannot be proven deterministically, so they never trigger a penalty.

---

## 8. Data sources

| Source | Data used | Standard status |
|---|---|---|
| **x402** | Payment settlements (USDC transfers, authorizations) | Payment protocol for agents, many extensions in progress |
| **ERC-8183** | Escrowed jobs: client, provider, evaluator, budget, status | Draft |
| **ERC-8004** | Agent identity, verified wallet, reviews | Draft, deployed on many chains |
| **ERC-8505** | Evaluated work records, rebuilt from escrows | Draft (PR open) |
| **ERC-8478** | Check that an x402 payment recipient is really the agent | Draft |

Starting chain: **Base**, where most x402 and ERC-8183 activity takes place.

---

## 9. Integration with distributors

RealFlow Gate **does not distribute** rewards and **does not hold** funds. It provides a filter to existing distributors.

```mermaid
flowchart LR
    subgraph RFG["RealFlow Gate"]
        ROOT["🌳 Final exclusion root"]
    end
    ROOT --> A1["Merkl adapter<br/>(campaign blacklist)"]
    ROOT --> A2["Brevis adapter"]
    ROOT --> A3["Hedgey adapter"]
    ROOT --> A4["Generic Merkle distributor"]
    A1 & A2 & A3 & A4 --> PAY["💸 Rewards<br/>paid to real flows"]
    ROOT --> REP["📄 Public report<br/>amount withheld, rules applied"]
```

Distributors are **partners**, not competitors: they gain a public, contestable filter without having to expose their own logic.

---

## 10. Business model

### Principle: get paid only on the money saved

```mermaid
flowchart LR
    B["Program budget<br/>e.g. $100,000"] --> G{"RealFlow Gate"}
    G -->|"real flows"| R["Paid to participants<br/>e.g. $79,000"]
    G -->|"excluded flows"| X["Withheld<br/>e.g. $21,000"]
    X --> H["Fee<br/>10–20% of withheld<br/>e.g. $2,100–$4,200"]
    X --> K["Stays with the funder<br/>e.g. $16,800–$18,900"]
    H --> SPL["Split fixed in code:<br/>scorers, challengers,<br/>integrator, reserve"]
```

*Amounts are illustrative.*

### Revenue streams

| Stream | Description |
|---|---|
| **Success fees** | 10–20% of amounts withheld or recovered, like a collection agency. |
| **Replay reports** | Retroactive analysis of a past program: "you paid $X to provable wash activity". |
| **Custom rules** | Rules designed for a specific program, then published in the registry. |
| **First scorer and challenger bot** | Run by the team, they earn their share of fees and rewards. |
| **Wash-corrected metrics API** | Real activity per agent or per ecosystem, net of wash. |

**Estimated order of magnitude:** $100k–$500k a year with 3 to 10 paying funders. **This is a speculative estimate.** For reference, the anti-Sybil leader (Human Passport) reports about $1M in annual revenue.

### Why funders would pay

- They **already** pay to distribute: Merkl charges about 3%, decreasing with volume.
- The cost **comes out of money that was leaking**: without RealFlow Gate, the withheld amount would have gone to wash activity.
- The verdict is **public and defensible** in front of their community or governance.

---

## 11. Why a hyperstructure

| Property | How RealFlow Gate meets it |
|---|---|
| **Unstoppable** | Contracts are immutable and have no admin. They keep running even if the team disappears. |
| **Fixed or zero fee** | The fee rate is set per program when it is created and cannot be changed afterwards. |
| **Expansive** | Integrators who bring a program earn a share fixed in the code (builder fee). Scorers and challengers get paid. |
| **Permissionless** | Anyone can propose a rule, become a scorer, challenge, or create a program. |
| **Positive sum** | Funders save money, honest participants receive more, agent reputation becomes reliable. |
| **Credibly neutral** | Rules are public and replayable. The team has no special power over verdicts. |

**What is not a hyperstructure, by design:** cluster analytics, reports, sales to funders and custom rules belong to a **company** on top of the protocol. That layer funds the core.

---

## 12. Landscape and competition

| Player | What it does | Difference from RealFlow Gate |
|---|---|---|
| **Merkl** | Optimistic-root reward distributor, automatic anti-wash blacklist | Rules not published; disputes only refund, no reward |
| **Fuul** | Proprietary machine-learning anti-fraud | Black box |
| **Chaos Labs** | Wash exclusion for programs such as dYdX | Confidential formula |
| **Brevis Incentra** | ZK-proven incentive eligibility | Does not check payer independence |
| **x402stats, Artemis filter** | Public measurement of x402 activity | Free measurement only; no payouts depend on it |
| **Sybil bounties (LayerZero…)** | One-off rewards for reporting Sybils | Manual, ad hoc |

**Where RealFlow Gate fits:** a **public, recomputable and contestable** verdict, challengers **paid out of what is recovered**, plugged into existing distributors.

---

## 13. Limits and threat model

**What the rules prove, and what they do not.** A rule proves that a pattern exists in the data (for example: the payer was funded by the payee). It does not prove intent, nor that a flow that was not excluded is honest.

| Threat | Response | Status |
|---|---|---|
| Direct self-payment | `R-SELF` | Handled |
| Fake customers funded by the seller | `R-FUND-k` | Handled up to *k* hops |
| Circular flows | `R-LOOP` | Handled within the chosen window |
| Funding through an exchange or a bridge | Out of reach of deterministic rules; advisory signal | **Unsolved** |
| Coordinated account groups with no visible on-chain link | Advisory signal only | **Unsolved** |
| Dishonest scorer | Bond + challenge game | Handled |
| Abusive challenges | Small challenger bond | Handled |
| The funder prefers inflated numbers | None, it is a business risk | Accepted risk |
| A competitor adds public rules | Head start, data, challenger network | Accepted risk |

**Main limit:** the most sophisticated wash activity (clusters funded from exchanges, with no direct on-chain link) escapes provable rules. RealFlow Gate flags it as advisory but does not penalize it. The project says so plainly rather than promising the impossible.

---

## 14. Legal and privacy

- **GDPR.** A wallet address can be personal data, and publishing named verdicts could amount to profiling. RealFlow Gate therefore publishes **roots** on-chain, phrases results as "not eligible under rules vX", and provides an **appeal** path.
- **No custody of funds.** RealFlow Gate neither receives nor distributes rewards: it provides a filter. This avoids the MiCA and PSD2 regimes tied to holding third-party funds.
- **No insurance.** RealFlow Gate guarantees no refund and sells no coverage.
- **Legal review** planned before any pilot with real flows.

---

## 15. Roadmap

```mermaid
flowchart LR
    P0["Phase 0 · Weeks 1-2<br/>Replay on a real program<br/>quantified report"]
    P1["Phase 1 · Weeks 3-6<br/>5 funders contacted<br/>pay-for-results pilot"]
    P2["Phase 2 · Weeks 5-8<br/>Contracts on testnet<br/>Merkl adapter"]
    P3["Phase 3 · Weeks 9-12<br/>Real pilot epoch<br/>$10-50k"]
    P4["Phase 4 · After<br/>Mainnet, open catalog,<br/>ERC-8505 profile"]
    P0 --> P1 --> P3
    P0 --> P2 --> P3 --> P4
```

| Phase | Content | Deliverable |
|---|---|---|
| **0. Replay** | Index x402 payments (Base) and ERC-8183 jobs, then run the deterministic rules over them. Apply them to a real program's past payments. | Public report: "$X paid to provable wash activity, here are the transactions" |
| **1. Validation** | Send the report to 5 funders or delegates. Offer a pay-for-results pilot. Approach Merkl as a partner. | At least one pilot accepted |
| **2. Contracts** | `RuleRegistry`, `EpochRoots`, `DisputeGame` on testnet. Adapter that reads the root as a Merkl blacklist. | End-to-end demo |
| **3. Pilot** | One real epoch of $10–50k, with a public challenge bounty. | Before/after report posted on the governance forum |
| **4. Opening** | Mainnet deployment, rule catalog open to contributions, rules proposed as an anti-collusion profile for ERC-8505. | Public protocol |

---

## 16. Success and stop criteria

**Success:**

- a replay report shows a significant amount of provable wash activity in a real program;
- at least one funder accepts a pay-for-results pilot;
- during the pilot, at least one challenge is filed by a third party (the game works);
- the withheld amount comfortably covers the pilot's costs.

**Stop:**

- **no funder accepts a pilot within 6 weeks** of the report being sent;
- or the replay shows that wash activity provable by deterministic rules is negligible.

In that case, the project stops or refocuses rather than building a protocol nobody uses.

---

## 17. What RealFlow Gate is not

- **Not a reward distributor:** it filters, it does not pay.
- **Not a global reputation score:** it says which flows count for a given program, under public rules.
- **Not a judge of intent:** it proves patterns in data, not good or bad faith.
- **Not an insurer:** no refund guarantee.
- **Not a token project:** no token is needed for it to work.

---

## 18. Glossary

| Term | Definition |
|---|---|
| **Wash trading** | Activity manufactured to look real: self-payments, loops, fake customers. |
| **Incentive program** | A budget distributed to participants based on their activity (airdrops, rewards, grants). |
| **Distributor** | A service that computes and pays out rewards (Merkl, Brevis, Hedgey…). |
| **Merkle root** | A single fingerprint of a list; it lets you prove that an item belongs to it. |
| **Epoch** | The period over which rewards are computed (for example one week). |
| **Scorer** | A bonded actor that applies the rules and publishes the exclusion root. |
| **Challenger** | Anyone who proves that a verdict is wrong. |
| **Bond** | A deposit that is slashed if its owner is proven wrong. |
| **x402** | HTTP payment protocol for agents. |
| **ERC-8183** | Ethereum standard (Draft) for escrowed agent jobs. |
| **ERC-8004** | Ethereum standard (Draft) for agent identity and reputation. |
| **ERC-8505** | Ethereum standard (Draft) for evaluated work records. |
| **ERC-8478** | Ethereum standard (Draft) for x402 payee verification. |
| **Hyperstructure** | A protocol that runs indefinitely, with no admin, no permission, and zero or pre-set fees. |
| **Builder fee** | A share fixed in the code for the integrator who brings the program. |

---

## 19. Contributing

The project is at the design stage. The most useful contributions right now:

- **Real cases of wash activity** on x402, ERC-8183 or incentive programs, with the transactions.
- **Proposals for deterministic rules**, with their test cases.
- **Funder needs:** how you distribute today, what you would pay for.
- **Critiques** of the threat model and the challenge game.

Open an issue to start the discussion.

---

*The figures cited come from research carried out in December 2026 on public sources (arXiv papers, GitHub issues, forums). Several are self-reported by the projects concerned or not yet independently verified: confirm them before any use.*
