# Atelier – génération de télémétrie PlayPulse

Générateur Python **paramétrable, reproductible et volontairement imparfait** de télémétrie
de jeu en ligne : joueurs, événements de session, métriques serveur et anomalies injectées.
Python 3.9+, bibliothèque standard uniquement (pytest pour les tests). Pas de Cassandra
dans cette séance : tout est exporté en CSV.

## Lancement

Depuis la racine du dépôt :

```bash
python -m ingest.seed --players 300 --days 21 --events 20000 --seed 42 --anomaly-rate 0.05
```

| Option | Défaut | Rôle |
|---|---|---|
| `--players` | 300 | nombre de joueurs |
| `--days` | 21 | nombre de jours simulés (≥ 6) à partir du 2026-11-01 |
| `--events` | 20000 | volume **minimum** d'événements (la simulation s'intensifie si besoin) |
| `--seed` | 42 | graine de génération ; les anomalies utilisent `seed + 1` |
| `--anomaly-rate` | 0.05 | part d'événements (et de joueurs) rendus invalides, entre 0 et 1 |
| `--output` | `data` | dossier des CSV |

Tests :

```bash
pip install -r requirements.txt
python -m pytest
```

## Organisation du dépôt (projet PlayPulse)

Ce générateur est la **partie 1** du projet PlayPulse (sujet § 3.1). Le dépôt accueille
toutes les parties du projet :

```
TP-Python-Cassandra-M1/
├── ingest/       partie 1 : génération de la télémétrie (+ insertion Cassandra, à venir)
├── tests/        tests pytest du générateur
├── data/         CSV générés (ignorés par git)
├── cql/          partie 2 : schema.cql, queries.cql (à venir)
├── scripts/      partie 2 : cluster.sh (à venir)
├── notebooks/    parties 3 et 4 : 01_analyse.ipynb, 02_churn.ipynb (à venir)
└── README.md, requirements.txt, pytest.ini, .gitignore
```

Les `.gitkeep` ne servent qu'à faire exister les dossiers vides dans git ; on les supprime
quand le dossier reçoit ses premiers fichiers. Toutes les commandes se lancent depuis la
racine du dépôt.

## Organisation du code

| Fichier | Rôle |
|---|---|
| `ingest/generator.py` | joueurs, événements, métriques (+ toutes les constantes de réalisme) |
| `ingest/anomalies.py` | injection contrôlée des anomalies et contrôle qualité `validate_event` |
| `ingest/statistics.py` | `describe` (moyenne, écart-type de population, min, max, médiane) et affichage |
| `ingest/seed.py` | CLI : enchaîne génération → anomalies → export des 4 CSV → statistiques |
| `tests/test_generator.py` | 19 tests pytest |

Pipeline : profils joueurs → sessions et événements → métriques (sur données propres) →
injection des anomalies → export CSV et statistiques.

## Fichiers produits (`data/`)

| Fichier | Une ligne = | Colonnes |
|---|---|---|
| `players.csv` | un joueur | `player_id`, `pseudo`, `country`, `region`, `platform`, `signup_date`, `segment`, `is_valid`, `anomaly_type` |
| `events.csv` | un événement | `event_id`, `player_id`, `session_id`, `day`, `event_ts`, `event_type`, `game_mode`, `match_duration_s`, `score`, `amount_eur`, `latency_ms`, `region`, `platform`, `is_valid`, `anomaly_type` |
| `metrics.csv` | une région × un jour × une heure | `region`, `day`, `hour`, `players_online`, `avg_latency_ms`, `p95_latency_ms` |
| `anomalies.csv` | une anomalie injectée | `anomaly_id`, `anomaly_type`, `table`, `record_id`, `field`, `original_value`, `injected_value` |

Les dates sont au format ISO 8601 : `signup_date` = `2026-03-25`,
`event_ts` = `2026-11-01T19:42:10+00:00` (UTC, à la seconde). Les champs sans objet
(ex. `score` d'un `login`) sont vides.

`data/` est ignoré par git : les fichiers se régénèrent à l'identique avec la même graine.

## Choix de génération (distributions)

Toutes les constantes sont en tête de `ingest/generator.py`.

### Joueurs

| Attribut | Distribution | Outil |
|---|---|---|
| Région | EU 45 %, NA 25 %, ASIA 15 %, SA 10 %, OCE 5 % (répartition du cours) | `rng.choices` pondéré |
| Pays | uniforme parmi les pays de la région (ex. EU : FR, DE, ES, IT, GB) | `rng.choice` |
| Plateforme | PC 40 %, console 40 %, mobile 20 % | `rng.choices` pondéré |
| Segment | fidèle 50 %, occasionnel 25 %, décrocheur 25 % | `rng.choices(k=n)` |
| `signup_date` | uniforme entre 1 et 365 jours avant le début de la période | `rng.randint` |
| `player_id` | UUID v4 construit à partir de `rng.getrandbits(128)` (reproductible, contrairement à `uuid4()`) | |
| `pseudo` | `Player0000` … unique | |

Les proportions sont des **tirages** : sur 300 joueurs on obtient environ, pas exactement, les
cibles (graine 42 : EU 44 %, décrocheurs 25 %).

Le **segment pilote la simulation mais ne doit pas servir de feature** pour prédire le churn.
Les informations internes à la simulation (niveau de base, mode préféré, jour d'abandon) sont
gardées hors du dictionnaire joueur et n'apparaissent donc pas dans `players.csv`.

### Sessions

Chaque session suit le scénario : `login` → 1 à N × (`match_start` → `match_end`) →
`purchase` éventuel → `logout`. Un `crash` survient pendant une partie et **interrompt** la
session : pas de `match_end` ni de `logout` après lui. Deux sessions d'un même joueur ne se
chevauchent jamais.

| Règle | Valeur |
|---|---|
| Probabilité de jouer un jour | fidèle 80 %, occasionnel 35 %, décrocheur 75 % puis en baisse |
| Bonus week-end | × 1,15 (fidèle, décrocheur), × 1,6 (occasionnel) |
| Sessions par jour joué | 1, 2 ou 3 : 80/17/3 % en semaine, 65/25/10 % le week-end |
| Parties par session | fidèle 1–5, occasionnel 1–3, décrocheur 1–4 en diminuant |
| Mode de jeu | ranked 35 %, quick 45 %, coop 20 % ; 60 % du temps le mode préféré du joueur |
| Durée d'une partie | `gauss` par mode : ranked 22 ± 5 min, quick 9 ± 2 min, coop 18 ± 4 min, bornée à [3 min, 1 h] |
| Score | `gauss(niveau du joueur + tendance, 120)`, borné à ≥ 0 ; niveau = `gauss(1000, 150)` |
| Achat | en fin de session : fidèle 6 %, occasionnel 3 %, décrocheur 2 % ; 0,99 à 19,99 € |
| Crash (par partie) | mobile 4 %, PC 1 %, console 0,8 % |

### Heure locale et UTC

L'heure de début de session est tirée **en heure locale** de la région avec des poids par
heure : creux la nuit (0h–6h), activité moyenne en journée, **pic de 18h à 23h**, et
après-midi (13h–17h) renforcé × 1,8 le week-end. Elle est ensuite convertie en **UTC** avec un
décalage fixe par région : EU +1, NA −5, ASIA +8, SA −3, OCE +11 (heures de novembre,
simplifiées : un seul fuseau par région). `event_ts`, `day` et `hour` des métriques sont en UTC ;
c'est pourquoi les premiers événements (Asie, Océanie) sont datés du 31 octobre.

Résultat (graine 42) : 59 % des connexions entre 18h et 23h locales, 4 % entre 0h et 6h,
≈ 290 connexions par jour le week-end contre ≈ 200 en semaine.

### Latence

`gauss(moyenne de la région, écart-type)`, multipliée par un facteur de plateforme
(PC × 1, console × 1,1, mobile × 1,3), bornée à **≥ 5 ms** : EU 40 ± 10, NA 50 ± 12,
ASIA 80 ± 20, SA 95 ± 25, OCE 110 ± 25 ms. Les valeurs négatives sont réservées aux anomalies.

### Décrochage

Les décrocheurs (≈ 25 %, dans la fourchette 20–30 % du cours) reçoivent un jour d'abandon entre
40 % de la période et `days − 5`. Jusque-là, leur probabilité de jouer, leur nombre de parties
et leur score baissent progressivement, et leur latence se dégrade (jusqu'à + 50 %). Ils
ne jouent plus du tout pendant les 5 derniers jours : la cible de churn du projet (« aucune
session sur les 5 derniers jours ») est vraie pour eux, et ces signaux de comportement
permettront de la prédire sans utiliser le segment. Quelques occasionnels n'ont, par hasard,
pas joué non plus sur cette fenêtre : c'est du bruit réaliste.

### Volume minimal

Si une simulation produit moins de `--events` événements, le nombre de sessions par jour est
augmenté proportionnellement et la simulation est relancée (de façon déterministe).
Avec les valeurs par défaut, la première passe suffit (≈ 35 600 événements).

## Métriques serveur

Agrégation par **région × jour UTC × heure UTC** :

- `players_online` : nombre de joueurs **distincts** ayant émis au moins un événement dans
  l'heure ;
- `avg_latency_ms` : moyenne des latences des événements de l'heure ;
- `p95_latency_ms` : 95e percentile, méthode du rang le plus proche.

Approximations assumées :

- un joueur est « en ligne » dès qu'il émet un événement dans l'heure ; une partie de 20 min
  à cheval sur deux heures n'est pas comptée dans l'heure du milieu si elle n'y émet rien ;
- seules les heures avec au moins un événement ont une ligne (pas de ligne à 0) ;
- les métriques sont calculées **avant** l'injection des anomalies, donc sur des données propres.

## Anomalies

Une anomalie est une **violation de règle**, pas une valeur rare : une latence de 219 ms est
atypique mais valide, une latence de −40 ms est invalide.

Injection avec une **graine dédiée** (`seed + 1`), sur des **copies** des événements :

1. on tire au hasard `round(nb_événements × taux)` événements ;
2. pour chacun, on choisit une anomalie **compatible** avec son type : 50 % de chances pour une
   anomalie propre à ce type (score, durée, achat, orphelin) quand il y en a une, sinon une
   anomalie générique ;
3. `missing_pseudo` touche séparément `round(nb_joueurs × taux)` joueurs.

| Type | Cible | Modification |
|---|---|---|
| `negative_latency` | tout événement | `latency_ms` = −1 à −500 |
| `negative_duration` | `match_end`, `crash` | `match_duration_s` passé en négatif |
| `negative_score` | `match_end` | `score` passé en négatif |
| `negative_purchase` | `purchase` | `amount_eur` passé en négatif |
| `invalid_region` | tout événement | `XX`, `EUROPE` ou `MARS` |
| `invalid_platform` | tout événement | `tablet`, `SMART_TV` ou `unknown` |
| `invalid_timestamp` | tout événement | texte non ISO (`32/11/2026 19:00`, mois 13, vide…) |
| `orphan_match_end` | `match_end` | son `match_start` est **supprimé** |
| `missing_pseudo` | joueur | `pseudo` vide |

Traçabilité : chaque ligne porte `is_valid` et `anomaly_type`, et `anomalies.csv` garde la
valeur d'origine et la valeur injectée. `validate_event()` retrouve indépendamment chaque
anomalie à partir des seules valeurs (sauf l'orphelin, qui demande de regarder la session).

**Lignes invalides ≠ nombre d'anomalies** : avec la graine 42 il y a 1 799 anomalies,
mais 1 784 événements invalides (les 15 autres sont des joueurs), et `events.csv` compte
83 lignes de moins que la simulation, car chaque `orphan_match_end` supprime un `match_start`.
Les achats étant rares, `negative_purchase` l'est aussi (2 avec la graine 42).

## Statistiques affichées

Volume et durée de génération, joueurs par région / plateforme / segment, événements par type,
événements valides et invalides, anomalies par type, puis moyenne, écart-type (de population),
min, max et médiane de la latence, de la durée des parties, du score et des joueurs en ligne
par heure, calculés sur les **événements valides uniquement**. Extrait (graine 42) :

```
                           moyenne  écart-t.       min       max   médiane
  latence                     64.7      30.6         5       219      55.0  ms
  durée des parties          907.2     413.4       180      2256     818.0  s
  latence moyenne par région : ASIA=90 ms, EU=45 ms, NA=56 ms, OCE=118 ms, SA=111 ms
  taux de crash par partie   : PC=1.2%, console=0.8%, mobile=3.7%
```

La moyenne de la latence (64,7 ms) est au-dessus de la médiane (55 ms) : la distribution est
tirée vers le haut par les régions lointaines et le mobile.

## Limites

- Un seul fuseau horaire par région, sans changement d'heure ; pays et région ne changent pas
  la latence à l'intérieur d'une région.
- Pas de nouveaux joueurs pendant la période : tous sont inscrits avant le 2026-11-01, ce qui
  limite l'étude de la rétention à J+1 / J+7 par cohorte d'inscription.
- Les comportements sont indépendants entre joueurs (pas de parties communes, pas de pannes
  serveur régionales).
- Le passage par `gauss` puis le bornage crée de petits pics aux bornes (latence 5 ms, durée
  3 min).
- `players_online` est une approximation par événements, pas une mesure de présence.
- Les proportions sont tirées au hasard : elles varient légèrement d'une graine à l'autre.
