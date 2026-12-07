# RealFlow Gate

🇫🇷 Français · [🇬🇧 English](README.en.md)

**Un filtre anti-wash public, vérifiable et contestable pour les programmes d'incentives : seuls les flux réels sont récompensés.**

> Les programmes d'incentives (fondations, trésoreries de DAO, conseils de grants, marketplaces d'agents) paient de « l'activité » ou du « volume ». Une grande partie de cette activité est fabriquée : un acteur se paie lui-même, fait circuler l'argent en boucle ou s'auto-évalue. Les outils anti-fraude actuels gardent leurs règles secrètes. RealFlow Gate publie des règles que **n'importe qui peut rejouer**, laisse **n'importe qui contester** un verdict, et n'est payé **que sur l'argent qu'il fait économiser**.

**Statut :** conception. Pas encore de code.
**Licence :** Apache 2.0
**Langue :** ce document est la version française. La version anglaise est [README.en.md](README.en.md).

---

## Sommaire

1. [En une minute](#1-en-une-minute)
2. [Le problème](#2-le-problème)
3. [La solution](#3-la-solution)
4. [Architecture](#4-architecture)
5. [Le cycle d'une époque](#5-le-cycle-dune-époque)
6. [Le catalogue de règles](#6-le-catalogue-de-règles)
7. [Le jeu de contestation](#7-le-jeu-de-contestation)
8. [Sources de données](#8-sources-de-données)
9. [Intégration avec les distributeurs](#9-intégration-avec-les-distributeurs)
10. [Modèle économique](#10-modèle-économique)
11. [Pourquoi une hyperstructure](#11-pourquoi-une-hyperstructure)
12. [Paysage et concurrence](#12-paysage-et-concurrence)
13. [Limites et modèle de menace](#13-limites-et-modèle-de-menace)
14. [Cadre juridique et vie privée](#14-cadre-juridique-et-vie-privée)
15. [Feuille de route](#15-feuille-de-route)
16. [Critères de succès et d'arrêt](#16-critères-de-succès-et-darrêt)
17. [Ce que RealFlow Gate n'est pas](#17-ce-que-realflow-gate-nest-pas)
18. [Glossaire](#18-glossaire)
19. [Contribuer](#19-contribuer)

---

## 1. En une minute

**Exemple.** Une fondation distribue 100 000 $ par mois aux agents IA qui génèrent le plus de paiements. Un acteur crée dix portefeuilles, les finance depuis le même compte, et les fait se payer entre eux. Sur le tableau de bord, il apparaît comme le meilleur agent et touche une grosse part de la récompense.

**Avec RealFlow Gate :**

1. La fondation choisit un ensemble de règles publiques (par exemple : « un paiement ne compte pas si le payeur a été financé par le bénéficiaire »).
2. À chaque période, un *scoreur* applique ces règles et publie la liste des flux exclus, sous forme d'une empreinte (racine de Merkle).
3. Pendant une fenêtre de contestation, **n'importe qui** peut rejouer une règle et prouver une erreur. Le scoreur fautif perd sa caution.
4. Le distributeur de récompenses (Merkl, Brevis, Hedgey…) applique la liste d'exclusion avant de payer.
5. RealFlow Gate touche un pourcentage **des montants qui n'ont pas été versés au wash**. S'il n'économise rien, il ne gagne rien.

```mermaid
flowchart LR
    F["🏦 Financeur<br/>fondation, DAO,<br/>conseil de grants"] -->|"choisit des règles"| R["📜 Règles publiques<br/>versionnées"]
    D[("⛓️ Données on-chain<br/>x402, ERC-8183,<br/>ERC-8004")] --> S["🧮 Scoreur cautionné"]
    R --> S
    S -->|"publie"| X["🌳 Racine d'exclusion"]
    X --> C{"⚖️ Fenêtre de<br/>contestation"}
    C -->|"aucune erreur prouvée"| G["✅ Racine finale"]
    C -->|"erreur prouvée"| P["💸 Caution du scoreur<br/>→ contestataire"]
    G --> M["📤 Distributeur<br/>Merkl, Brevis…"]
    M -->|"paie seulement<br/>les flux réels"| U["🤖 Participants honnêtes"]
```

---

## 2. Le problème

### 2.1 Les programmes d'incentives paient de l'activité fictive

Les écosystèmes d'agents IA et de paiements on-chain distribuent des incitations calculées sur l'activité : nombre de transactions, volume payé, jobs terminés. Or cette activité est **bon marché à fabriquer**.

Ordres de grandeur relevés dans nos recherches préalables (décembre 2026, à revérifier) :

| Constat | Source |
|---|---|
| ~21 % des règlements x402 sur Base sont fictifs, et ~64 % restent à l'intérieur d'un groupe d'adresses liées | arXiv 2607.12575 |
| Sur ~44 M$ de volume x402 étudié, seuls ~187 k$ atteignent de façon prouvable un service identifié | arXiv 2607.12575 |
| 94,85 % du volume des jobs ERC-8183 terminés (contrat AgenticCommerceV3 sur Base) est évalué par le client lui-même | Ethereum Magicians, fil ERC-8183, message #494 |
| Seuls ~0,13 à 0,15 % des avis ERC-8004 sur Base sont précédés d'un paiement de l'évaluateur à l'agent | AgenticFinanceGraph, mesures mensuelles |
| 59 à 91 % des évaluateurs ERC-8004 présentent un comportement Sybil coordonné selon la chaîne | Xiong et al., arXiv 2606.26028 |
| Une issue publique de Virtuals ACP (#172) signale qu'un pool d'incentives d'environ 163 k$ récompense du wash | GitHub Virtuals |

### 2.2 Qui perd de l'argent

```mermaid
flowchart TB
    W["🎭 Wash trading<br/>auto-paiements, boucles,<br/>auto-évaluation"] --> L1["🏦 Financeurs<br/>budget versé à des faux flux"]
    W --> L2["🤖 Participants honnêtes<br/>leur part est diluée"]
    W --> L3["📊 Investisseurs, analystes<br/>taille de marché surestimée"]
    W --> L4["🧭 Reputation ERC-8004<br/>polluée à la source"]
```

### 2.3 Pourquoi les outils actuels ne suffisent pas

- **Règles secrètes.** Les distributeurs et prestataires anti-fraude (Merkl, Fuul, Chaos Labs…) appliquent des filtres dont la formule n'est pas publiée. Un financeur ne peut ni vérifier ni contester.
- **Pas d'incitation à trouver les erreurs.** Quand un mécanisme de contestation existe, il rembourse au mieux ; il ne paie pas ceux qui trouvent la fraude.
- **Pas de lien avec la réputation.** Les flux filtrés ne nourrissent pas les registres de réputation des agents (ERC-8004, ERC-8505), qui restent pollués.

---

## 3. La solution

RealFlow Gate combine quatre éléments :

| Élément | Rôle |
|---|---|
| **Un registre de règles** | Des règles anti-wash immuables, versionnées, adressées par leur empreinte. Chaque règle est **déterministe** : n'importe qui obtient le même résultat avec les mêmes données. |
| **Des scoreurs cautionnés** | Ils appliquent les règles d'un programme et publient, à chaque époque, une racine d'exclusion. Ils déposent une caution. |
| **Un jeu de contestation** | Pendant une fenêtre, n'importe qui peut prouver qu'une exclusion (ou une inclusion) est fausse en rejouant la règle. Le gagnant prend la caution du scoreur. |
| **Un adaptateur pour distributeurs** | La racine finale est lue comme filtre par les distributeurs de récompenses existants. RealFlow Gate ne détient jamais les fonds. |

**Principe directeur : séparer ce qui est prouvable de ce qui est une opinion.**

- Les règles **prouvables** (le payeur a été financé par le bénéficiaire, l'argent revient à son point de départ…) sont dans le jeu de contestation et peuvent entraîner des sanctions.
- Les signaux **statistiques** (score de groupe, comportement suspect) restent **consultatifs** : ils sont publiés, peuvent être contestés par appel, mais ne déclenchent jamais de sanction automatique.

---

## 4. Architecture

```mermaid
flowchart TB
    subgraph OFF["Hors chaîne"]
        IDX["📥 Indexeur<br/>paiements x402, jobs ERC-8183,<br/>registres ERC-8004 / 8478"]
        RUN["⚙️ Moteur de règles<br/>runner WASM déterministe"]
        ADV["📈 Analytique consultative<br/>graphe de financement, clusters"]
        IDX --> RUN
        IDX --> ADV
    end

    subgraph ON["Sur la chaîne (immuable, sans admin)"]
        REG["📜 RuleRegistry<br/>règles par empreinte"]
        PRG["🗂️ ProgramRegistry<br/>règles choisies par programme"]
        EPO["🌳 EpochRoots<br/>racines d'exclusion"]
        DIS["⚖️ DisputeGame<br/>cautions et contestations"]
        SPL["💰 FeeSplitter<br/>répartition des honoraires"]
        REG --> PRG
        PRG --> EPO
        EPO --> DIS
        DIS --> SPL
    end

    RUN -->|"racine + caution"| EPO
    RUN -->|"preuve d'erreur"| DIS
    ADV -.->|"rapport consultatif<br/>(jamais de sanction)"| PRG

    EPO --> ADP["🔌 Adaptateurs<br/>Merkl, Brevis, Hedgey,<br/>distributeur Merkle générique"]
    SPL --> FE["🧑‍💻 Intégrateurs / front-ends<br/>(builder fee)"]
    ADP --> ERC["🧭 Flux validés → ERC-8004 / ERC-8505"]
```

### Contrats prévus

| Contrat | Responsabilité |
|---|---|
| `RuleRegistry` | Enregistre chaque règle par l'empreinte de son code WASM et de sa spécification. Une règle ne peut jamais être modifiée ; une nouvelle version est une nouvelle règle. |
| `ProgramRegistry` | Un financeur déclare un programme : règles retenues, durée d'époque, fenêtre de contestation, caution minimale, taux d'honoraires. |
| `EpochRoots` | Reçoit les racines d'exclusion publiées par les scoreurs, avec leur caution. |
| `DisputeGame` | Reçoit les contestations, vérifie la preuve (rejeu de la règle sur les données engagées) et tranche. |
| `FeeSplitter` | Répartit les honoraires selon des parts fixées dans le code : scoreurs, contestataires, intégrateur qui a apporté le programme, réserve. |

---

## 5. Le cycle d'une époque

```mermaid
sequenceDiagram
    autonumber
    participant F as Financeur
    participant P as ProgramRegistry
    participant S as Scoreur
    participant E as EpochRoots
    participant C as Contestataire
    participant D as DisputeGame
    participant M as Distributeur (Merkl…)

    F->>P: Déclare le programme (règles, fenêtre, caution, taux)
    Note over S: Fin d'époque : indexation des flux
    S->>S: Applique les règles (runner WASM)
    S->>E: Publie la racine d'exclusion + caution
    Note over E,C: Fenêtre de contestation ouverte
    C->>C: Rejoue une règle sur une feuille
    alt Erreur trouvée
        C->>D: Soumet la preuve + petite caution
        D->>D: Vérifie le rejeu
        D-->>C: Caution du scoreur + prime
        D->>E: Invalide la racine, un autre scoreur republie
    else Aucune contestation valable
        E->>E: La racine devient finale
    end
    E->>M: Racine finale lue comme filtre
    M->>M: Calcule les récompenses sans les flux exclus
    M-->>F: Rapport : montant retenu
    F->>F: Honoraires = % du montant retenu
```

---

## 6. Le catalogue de règles

Les règles de la version 1 sont choisies parce qu'elles sont **prouvables avec des preuves d'inclusion** sur des données publiques. Chacune donne le même résultat pour tout le monde.

| Identifiant | Règle | Ce qu'elle détecte |
|---|---|---|
| `R-SELF` | Payeur = bénéficiaire, ou même déployeur | L'auto-paiement direct |
| `R-FUND-k` | Le payeur a été financé par le bénéficiaire, à *k* sauts au plus, dans une fenêtre de temps | Les faux clients financés par le vendeur |
| `R-LOOP` | L'argent revient au payeur dans une fenêtre donnée | Les boucles de circulation |
| `R-SELF-EVAL` | Job ERC-8183 où l'évaluateur est le client | Les jobs auto-validés |
| `R-PAYEE` | Le destinataire du paiement ne correspond pas au portefeuille vérifié de l'agent (ERC-8478) | Les détournements de bénéficiaire, les faux services |
| `R-ZERO` | Job terminé sans financement (budget nul) | Les historiques gonflés à coût nul |
| `R-DUST` | Montant sous un plancher défini par le programme | Le gonflement par micro-transactions |

```mermaid
flowchart TB
    T["Un flux<br/>(paiement ou job)"] --> Q1{"R-SELF<br/>payeur = bénéficiaire ?"}
    Q1 -- oui --> EX["❌ Exclu"]
    Q1 -- non --> Q2{"R-FUND-k<br/>payeur financé<br/>par le bénéficiaire ?"}
    Q2 -- oui --> EX
    Q2 -- non --> Q3{"R-LOOP<br/>l'argent revient ?"}
    Q3 -- oui --> EX
    Q3 -- non --> Q4{"R-SELF-EVAL<br/>évaluateur = client ?"}
    Q4 -- oui --> EX
    Q4 -- non --> Q5{"R-PAYEE / R-ZERO / R-DUST"}
    Q5 -- échec --> EX
    Q5 -- ok --> IN["✅ Compté"]
    IN -.-> ADV["📈 Signal consultatif<br/>(cluster, comportement)<br/>publié, jamais sanctionné"]
```

**Exigences pour qu'une règle entre dans le catalogue :**

- déterministe et rejouable dans le runner WASM ;
- uniquement des données publiques et engagées (blocs, logs, stockage) ;
- accompagnée de cas de test « doit exclure » et « doit garder » ;
- documentée avec ce qu'elle **ne** prouve **pas** ;
- proposée en parallèle comme profil anti-collusion testable pour ERC-8505, qui demande justement ce type de règles.

---

## 7. Le jeu de contestation

```mermaid
stateDiagram-v2
    [*] --> Publiée: le scoreur publie racine + caution
    Publiée --> Contestée: un contestataire prouve une erreur
    Publiée --> Finale: fenêtre expirée sans contestation valable
    Contestée --> Invalidée: preuve valide
    Contestée --> Publiée: preuve invalide (le contestataire perd sa caution)
    Invalidée --> Publiée: un autre scoreur republie
    Finale --> [*]
```

**Incitations :**

| Acteur | Gagne | Perd |
|---|---|---|
| Scoreur honnête | Une part des honoraires | Rien |
| Scoreur fautif | — | Sa caution, au profit du contestataire |
| Contestataire qui a raison | La caution du scoreur + une prime sur les honoraires | — |
| Contestataire qui a tort | — | Sa petite caution (anti-spam) |

**Ce qui n'entre pas dans le jeu :** les signaux statistiques et les sondes de disponibilité des services. Ils ne peuvent pas être prouvés de façon déterministe, donc ils ne déclenchent jamais de sanction.

---

## 8. Sources de données

| Source | Données utilisées | Statut du standard |
|---|---|---|
| **x402** | Règlements de paiement (transferts USDC, autorisations) | Protocole de paiement pour agents, nombreuses extensions en cours |
| **ERC-8183** | Jobs sous séquestre : client, prestataire, évaluateur, budget, statut | Draft |
| **ERC-8004** | Identité des agents, portefeuille vérifié, avis | Draft, déployé sur de nombreuses chaînes |
| **ERC-8505** | Enregistrements de travail évalué, reconstruits depuis les séquestres | Draft (PR ouverte) |
| **ERC-8478** | Vérification que le destinataire d'un paiement x402 est bien l'agent | Draft |

Chaîne de départ : **Base**, où se concentre l'essentiel de l'activité x402 et ERC-8183.

---

## 9. Intégration avec les distributeurs

RealFlow Gate **ne distribue pas** les récompenses et **ne détient pas** de fonds. Il fournit un filtre aux distributeurs existants.

```mermaid
flowchart LR
    subgraph RFG["RealFlow Gate"]
        ROOT["🌳 Racine d'exclusion finale"]
    end
    ROOT --> A1["Adaptateur Merkl<br/>(blacklist de campagne)"]
    ROOT --> A2["Adaptateur Brevis"]
    ROOT --> A3["Adaptateur Hedgey"]
    ROOT --> A4["Distributeur Merkle générique"]
    A1 & A2 & A3 & A4 --> PAY["💸 Récompenses<br/>versées aux flux réels"]
    ROOT --> REP["📄 Rapport public<br/>montant retenu, règles appliquées"]
```

Les distributeurs sont des **partenaires**, pas des concurrents : ils gagnent un filtre public et contestable sans avoir à exposer leur propre logique.

---

## 10. Modèle économique

### Principe : être payé seulement sur l'argent économisé

```mermaid
flowchart LR
    B["Budget du programme<br/>ex. 100 000 $"] --> G{"RealFlow Gate"}
    G -->|"flux réels"| R["Versé aux participants<br/>ex. 79 000 $"]
    G -->|"flux exclus"| X["Retenu<br/>ex. 21 000 $"]
    X --> H["Honoraires<br/>10 à 20 % du retenu<br/>ex. 2 100 à 4 200 $"]
    X --> K["Reste au financeur<br/>ex. 16 800 à 18 900 $"]
    H --> SPL["Répartition codée :<br/>scoreurs, contestataires,<br/>intégrateur, réserve"]
```

*Les montants sont illustratifs.*

### Sources de revenus

| Source | Description |
|---|---|
| **Honoraires de résultat** | 10 à 20 % des montants retenus ou récupérés, comme un cabinet de recouvrement. |
| **Rapports « replay »** | Analyse rétroactive d'un programme passé : « vous avez versé X $ à du wash prouvable ». |
| **Règles sur mesure** | Conception de règles spécifiques à un programme, ensuite publiées dans le registre. |
| **Premier scoreur et bot contestataire** | Opérés par l'équipe, ils touchent leur part des honoraires et des primes. |
| **API de métriques corrigées** | Activité réelle par agent ou par écosystème, nette du wash. |

**Ordre de grandeur estimé :** 100 à 500 k$ par an avec 3 à 10 financeurs payants. **C'est une estimation spéculative.** Pour référence, le leader de l'anti-Sybil (Human Passport) déclare environ 1 M$ de revenus annuels.

### Pourquoi les financeurs paieraient

- Ils paient **déjà** pour distribuer : Merkl prélève environ 3 % dégressif.
- Le coût est **pris sur de l'argent qui fuyait** : sans RealFlow Gate, le montant retenu serait parti au wash.
- Le verdict est **public et défendable** devant leur communauté ou leur gouvernance.

---

## 11. Pourquoi une hyperstructure

| Propriété | Comment RealFlow Gate la respecte |
|---|---|
| **Inarrêtable** | Les contrats sont immuables et sans administrateur. Ils continuent de fonctionner même si l'équipe disparaît. |
| **Frais fixe ou nul** | Le taux d'honoraires est fixé par programme, au moment de sa création, et ne peut pas être changé ensuite. |
| **Expansive** | Les intégrateurs qui apportent un programme touchent une part fixée dans le code (builder fee). Les scoreurs et contestataires sont payés. |
| **Sans permission** | N'importe qui peut proposer une règle, devenir scoreur, contester, ou créer un programme. |
| **Somme positive** | Les financeurs économisent, les participants honnêtes reçoivent plus, la réputation des agents devient fiable. |
| **Crédiblement neutre** | Les règles sont publiques et rejouables. L'équipe n'a aucun pouvoir spécial sur les verdicts. |

**Ce qui n'est pas une hyperstructure, et c'est assumé :** l'analytique de cluster, les rapports, la vente aux financeurs et les règles sur mesure relèvent d'une **entreprise** au-dessus du protocole. C'est cette couche qui finance le noyau.

---

## 12. Paysage et concurrence

| Acteur | Ce qu'il fait | Différence avec RealFlow Gate |
|---|---|---|
| **Merkl** | Distributeur de récompenses à racine optimiste, blacklist anti-wash automatique | Règles non publiées ; la contestation ne fait que rembourser, sans prime |
| **Fuul** | Anti-fraude par machine learning propriétaire | Boîte noire |
| **Chaos Labs** | Exclusion du wash pour des programmes comme dYdX | Formule confidentielle |
| **Brevis Incentra** | Éligibilité aux incentives prouvée en ZK | Ne vérifie pas l'indépendance du payeur |
| **x402stats, filtre Artemis** | Mesure publique de l'activité x402 | Mesure gratuite, sans conditionner aucun paiement |
| **Bounties Sybil (LayerZero…)** | Primes ponctuelles pour signaler des Sybils | Manuel, ad hoc |

**La place de RealFlow Gate :** verdict **public, recalculable et contestable**, contestataires **payés sur la récupération**, branché sur les distributeurs existants.

---

## 13. Limites et modèle de menace

**Ce que les règles prouvent, et ce qu'elles ne prouvent pas.** Une règle prouve qu'un motif existe dans les données (par exemple : le payeur a été financé par le bénéficiaire). Elle ne prouve pas l'intention, ni qu'un flux non exclu est honnête.

| Menace | Réponse | Statut |
|---|---|---|
| Auto-paiement direct | `R-SELF` | Traité |
| Faux clients financés par le vendeur | `R-FUND-k` | Traité jusqu'à *k* sauts |
| Boucles de circulation | `R-LOOP` | Traité dans la fenêtre choisie |
| Financement via un exchange ou un bridge | Hors de portée des règles déterministes ; signal consultatif | **Non résolu** |
| Groupes de comptes coordonnés sans lien on-chain visible | Signal consultatif seulement | **Non résolu** |
| Scoreur malhonnête | Caution + jeu de contestation | Traité |
| Contestations abusives | Petite caution des contestataires | Traité |
| Le financeur préfère des chiffres gonflés | Aucun, c'est un risque commercial | Risque assumé |
| Un concurrent ajoute des règles publiques | Avance, données, réseau de contestataires | Risque assumé |

**Limite majeure :** le wash le plus sophistiqué (groupes financés depuis des exchanges, sans lien on-chain direct) échappe aux règles prouvables. RealFlow Gate le signale de façon consultative mais ne le sanctionne pas. Le projet le dit clairement plutôt que de promettre l'impossible.

---

## 14. Cadre juridique et vie privée

- **RGPD.** Une adresse de portefeuille peut être une donnée personnelle, et publier des verdicts nominatifs pourrait constituer du profilage. RealFlow Gate publie donc des **racines** on-chain, formule les résultats comme « non éligible selon les règles vX », et prévoit une **voie d'appel**.
- **Pas de détention de fonds.** RealFlow Gate ne reçoit ni ne distribue les récompenses : il fournit un filtre. Cela évite les régimes MiCA et DSP2 liés à la détention de fonds de tiers.
- **Pas d'assurance.** RealFlow Gate ne garantit aucun remboursement et ne vend aucune couverture.
- **Avis juridique** prévu avant tout pilote avec des flux réels.

---

## 15. Feuille de route

Le périmètre exact du MVP est détaillé dans [docs/MVP.md](docs/MVP.md).

```mermaid
flowchart LR
    P0["Phase 0 · Semaines 1-2<br/>Replay sur un programme réel<br/>rapport chiffré"]
    P1["Phase 1 · Semaines 3-6<br/>5 financeurs contactés<br/>pilote payé au résultat"]
    P2["Phase 2 · Semaines 5-8<br/>Contrats sur testnet<br/>adaptateur Merkl"]
    P3["Phase 3 · Semaines 9-12<br/>Époque pilote réelle<br/>10-50 k$"]
    P4["Phase 4 · Après<br/>Mainnet, catalogue ouvert,<br/>profil ERC-8505"]
    P0 --> P1 --> P3
    P0 --> P2 --> P3 --> P4
```

| Phase | Contenu | Livrable |
|---|---|---|
| **0. Replay** | Indexer les paiements x402 (Base) et les jobs ERC-8183, puis leur appliquer les règles déterministes. Les appliquer aux paiements passés d'un programme réel. | Rapport public : « X $ versés à du wash prouvable, voici les transactions » |
| **1. Validation** | Envoyer le rapport à 5 financeurs ou délégués. Proposer un pilote payé au résultat. Contacter Merkl comme partenaire. | Au moins un pilote accepté |
| **2. Contrats** | `RuleRegistry`, `EpochRoots`, `DisputeGame` sur testnet. Adaptateur qui lit la racine comme blacklist Merkl. | Démo de bout en bout |
| **3. Pilote** | Une époque réelle de 10 à 50 k$, avec prime de contestation publique. | Rapport avant / après publié sur le forum de gouvernance |
| **4. Ouverture** | Déploiement mainnet, catalogue de règles ouvert aux contributions, proposition des règles comme profil anti-collusion pour ERC-8505. | Protocole public |

---

## 16. Critères de succès et d'arrêt

**Succès :**

- un rapport « replay » montre un montant de wash prouvable significatif sur un programme réel ;
- au moins un financeur accepte un pilote payé au résultat ;
- pendant le pilote, au moins une contestation est déposée par un tiers (le jeu fonctionne) ;
- le montant retenu couvre largement les coûts du pilote.

**Arrêt :**

- **aucun financeur n'accepte de pilote dans les 6 semaines** suivant l'envoi du rapport ;
- ou le replay montre que le wash prouvable par des règles déterministes est négligeable.

Dans ce cas, le projet s'arrête ou se recentre plutôt que de construire un protocole que personne n'utilise.

---

## 17. Ce que RealFlow Gate n'est pas

- **Pas un distributeur de récompenses** : il filtre, il ne paie pas.
- **Pas un score de réputation global** : il dit quels flux comptent pour un programme donné, selon des règles publiques.
- **Pas un juge de l'intention** : il prouve des motifs dans les données, pas la bonne ou mauvaise foi.
- **Pas un assureur** : aucune garantie de remboursement.
- **Pas un projet de token** : aucun token n'est nécessaire au fonctionnement.

---

## 18. Glossaire

| Terme | Définition |
|---|---|
| **Wash trading** | Activité fabriquée pour paraître réelle : auto-paiements, boucles, faux clients. |
| **Programme d'incentives** | Budget distribué aux participants selon leur activité (airdrops, récompenses, grants). |
| **Distributeur** | Service qui calcule et verse les récompenses (Merkl, Brevis, Hedgey…). |
| **Racine de Merkle** | Empreinte unique d'une liste ; permet de prouver qu'un élément en fait partie. |
| **Époque** | Période de calcul des récompenses (par exemple une semaine). |
| **Scoreur** | Acteur cautionné qui applique les règles et publie la racine d'exclusion. |
| **Contestataire** | N'importe qui prouvant qu'un verdict est faux. |
| **Caution** | Somme déposée qui peut être perdue en cas de faute. |
| **x402** | Protocole de paiement HTTP pour agents. |
| **ERC-8183** | Standard Ethereum (Draft) de jobs d'agents sous séquestre. |
| **ERC-8004** | Standard Ethereum (Draft) d'identité et de réputation d'agents. |
| **ERC-8505** | Standard Ethereum (Draft) d'enregistrements de travail évalué. |
| **ERC-8478** | Standard Ethereum (Draft) de vérification du bénéficiaire x402. |
| **Hyperstructure** | Protocole qui fonctionne indéfiniment, sans administrateur, sans permission, avec des frais nuls ou fixés à l'avance. |
| **Builder fee** | Part fixée dans le code pour l'intégrateur qui apporte le programme. |

---

## 19. Contribuer

Le projet est au stade de la conception. Les contributions les plus utiles maintenant :

- **Des cas réels de wash** sur x402, ERC-8183 ou des programmes d'incentives, avec les transactions.
- **Des propositions de règles** déterministes, avec leurs cas de test.
- **Des besoins de financeurs** : comment vous distribuez aujourd'hui, ce que vous paieriez.
- **Des critiques** du modèle de menace et du jeu de contestation.

Ouvrez une issue pour démarrer la discussion.

---

*Les chiffres cités proviennent de recherches réalisées en décembre 2026 sur des sources publiques (articles arXiv, issues GitHub, forums). Plusieurs sont auto-déclarés par les projets concernés ou non encore vérifiés indépendamment : ils sont à confirmer avant toute utilisation.*
