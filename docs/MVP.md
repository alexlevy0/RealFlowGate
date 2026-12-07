# RealFlow Gate — périmètre du MVP

> **Avant qu'un programme d'incentives paie ses agents, RealFlow Gate lui indique quelles récompenses rémunèrent une demande financée par les bénéficiaires eux-mêmes, avec des preuves que n'importe qui peut rejouer.**

Ce document délimite ce que le MVP fait, ce qu'il ne fait pas, et comment on saura s'il fonctionne. Toute idée qui n'entre pas dans ce périmètre va dans la section « Plus tard », et non dans le code.

## 1. Le périmètre en une ligne

| Axe | Choix du MVP |
|---|---|
| Problème | L'autofinancement de la demande : le bénéficiaire d'une récompense finance lui-même les acheteurs qui génèrent son activité |
| Client | Les programmes de récompenses d'agents on-chain |
| Chaîne | Base |
| Moment | Avant le paiement d'une époque |
| Livraison | Un outil open source en ligne de commande et un rapport remis en privé au programme |

## 2. Ce que le MVP contient

### Entrée

- La liste des bénéficiaires d'une époque, avec leurs portefeuilles déclarés (portefeuille de l'agent, propriétaire, portefeuilles associés).
- Les transferts on-chain de la période, en USDC et en ETH, récupérés via un indexeur (Envio HyperSync pour le premier terrain).

### Règles

Règles déterministes, versionnées, publiques :

| Règle | Ce qu'elle constate |
|---|---|
| R-SELF | L'acheteur appartient à l'ensemble des portefeuilles du bénéficiaire |
| R-FUND-k | L'acheteur a été financé par cet ensemble, directement ou en k sauts au plus, avant ou pendant ses achats, pour au moins 50 % de sa dépense |
| R-LOOP | Même seuil, mais l'argent arrive peu après la fin de l'époque |

Les autres signaux (acheteurs partagés, financeur commun, ratios) restent **consultatifs** : ils sont affichés, mais n'excluent personne.

Corrections à intégrer avant le premier pilote :

1. Résoudre les contrats d'envoi groupé en leur expéditeur réel.
2. Ne pas traiter comme intermédiaire neutre (« hub ») une adresse dont plus de 50 % des entrées viennent d'un même ensemble de portefeuilles.
3. Recalculer le budget des chemins en 2 sauts à chaque transfert.
4. Compter les flux qui transitent par les contrats de paiement du protocole.

### Sortie

- Un fichier de verdicts, un par paire bénéficiaire-acheteur et par époque.
- Une liste d'exclusion et sa racine de Merkle, utilisable directement par le contrat de distribution.
- Un rapport court par époque.

### Quatre valeurs distinctes

Le rapport ne mélange jamais :

| Valeur | Définition |
|---|---|
| Revendiquée | Ce que le programme ou son API attribue |
| Observée | Ce que montrent les transferts on-chain |
| Vérifiée | Ce qui passe les règles |
| Distribuée | Ce qui a été réellement réclamé ou versé (contrats Merkle) |

### Quatre issues possibles

Chaque verdict prend l'une de ces valeurs :

- `CONFIRMED` : la règle est remplie, preuves à l'appui ;
- `PARTIAL` : la règle est remplie pour une partie de la dépense seulement ;
- `NOT_CONFIRMED` : la règle n'est pas remplie ;
- `INDETERMINATE` : les données ne permettent pas de conclure (financement non daté, arrivé après coup, preuve manquante).

Une absence de preuve n'est jamais présentée comme une preuve d'absence.

### Manifeste d'exécution

Chaque exécution écrit un `manifest.json` qui contient :

- la version du moteur (commit git) ;
- la version des règles et leurs paramètres (seuils, fenêtres, k) ;
- la fenêtre de blocs et l'empreinte SHA-256 de chaque fichier d'entrée ;
- l'empreinte des fichiers de sortie et la racine d'exclusion.

Avec le même manifeste, n'importe qui doit retrouver exactement les mêmes verdicts, sans dépendre d'un serveur officiel.

### Contestation

- Un bénéficiaire exclu ouvre une issue GitHub avec un modèle dédié : verdict contesté, preuve nouvelle, règle visée.
- Le réexamen produit un **nouveau** verdict qui référence l'ancien. Rien n'est effacé.
- Si la contestation révèle un défaut de règle, la règle change de version, et l'historique reste consultable.

## 3. Ce que le MVP ne contient pas

| Hors périmètre | Pourquoi |
|---|---|
| Dashboard, SaaS, API publique | Un rapport et un outil en ligne de commande suffisent pour un pilote |
| Jeton, DAO, vote | Pas de communauté à gouverner tant qu'il n'y a pas d'utilisateurs |
| Preuves humaines, attestations, réputation des vérificateurs | Elles font perdre la propriété « rejouable à l'identique » |
| Vérification de « n'importe quelle contribution » | Ce périmètre relève de Cooperation Protocol |
| Récompenses pour les chercheurs qui proposent des règles | Pertinent après un premier client payant |
| Autres chaînes, autres types de programmes | Après validation sur un premier terrain |
| IA qui décide d'un verdict | Jamais comme arbitre ; au mieux comme aide à la relecture |

## 4. Plan sur 4 semaines

| Semaine | Livrable |
|---|---|
| 1 | Les 4 corrections de règles, le manifeste d'exécution, la vérification des réclamations Merkle |
| 2 | Rapport v2 sur le premier terrain, reproductible en une commande |
| 3 | Vérifier que le programme étudié est toujours actif, repérer 2 ou 3 programmes semblables, prise de contact privée |
| 4 | Pilote sur une époque en cours : liste d'exclusion remise avant le paiement |

## 5. Critères de réussite

1. **Reproductibilité.** Une personne extérieure retrouve les mêmes chiffres en moins d'une heure à partir du manifeste.
2. **Précision.** Moins de 5 % de faux positifs sur un échantillon de verdicts relus à la main.
3. **Intérêt commercial.** Un programme accepte un rendez-vous, puis un pilote, même petit, payé ou au moins signé.

Si l'un des trois échoue, on corrige ce point avant d'ajouter quoi que ce soit.

## 6. Règles de communication

- On parle d'« autofinancement de la demande constaté on-chain » et de « non éligible selon les règles vX ». Jamais de « fraude » ni de « vol » : l'intention n'est pas établie.
- Un rapport qui nomme des bénéficiaires est d'abord remis en privé au programme concerné, avec un délai de réponse.
- Les adresses de portefeuille peuvent être des données personnelles : aucune publication nominative sans relecture juridique.

## 7. Plus tard

Idées gardées pour après le MVP, sans engagement :

- registre public des règles, avec versions et auteurs ;
- règles proposées par la communauté, évaluées sur des données de référence, avec récompense en USDC ;
- attestations on-chain des verdicts (EAS) ;
- plusieurs chaînes et plusieurs types de programmes ;
- passerelle vers Cooperation Protocol pour les contributions non financières.
