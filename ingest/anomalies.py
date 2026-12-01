import random
from datetime import datetime

from ingest.generator import PLATFORMS, REGIONS

ANOMALY_TYPES = [
    "negative_latency", "negative_duration", "negative_score",
    "invalid_region", "invalid_platform", "missing_pseudo",
    "invalid_timestamp", "negative_purchase", "orphan_match_end"
]

# Colonnes du registre anomalies.csv
ANOMALY_FIELDS = ["anomaly_id", "anomaly_type", "table", "record_id",
                  "field", "original_value", "injected_value"]

# Valeurs volontairement fausses
INVALID_REGIONS = ["XX", "EUROPE", "MARS"]
INVALID_PLATFORMS = ["tablet", "SMART_TV", "unknown"]
INVALID_TIMESTAMPS = ["2026-13-45T25:61:00+00:00", "32/11/2026 19:00", "not-a-timestamp", ""]

# Types d'événements sur lesquels chaque anomalie a un sens (None = tous).
# missing_pseudo n'est pas ici : il concerne la table players.
COMPATIBLE_EVENT_TYPES = {
    "negative_latency": None,
    "negative_duration": {"match_end", "crash"},
    "negative_score": {"match_end"},
    "invalid_region": None,
    "invalid_platform": None,
    "invalid_timestamp": None,
    "negative_purchase": {"purchase"},
    "orphan_match_end": {"match_end"},
}


def inject_anomalies(events, anomaly_rate, seed, players=None):
    """Injecte des anomalies contrôlées, une par enregistrement choisi.

    - Événements : on tire round(len(events) * anomaly_rate) événements au hasard,
      puis, pour chacun, un type d'anomalie COMPATIBLE avec son event_type
      (ex. negative_score seulement sur un match_end).
    - Joueurs : missing_pseudo touche round(len(players) * anomaly_rate) joueurs.
      Si `players` est fourni, ils sont modifiés EN PLACE (pseudo vide) et
      reçoivent aussi is_valid / anomaly_type.
    - Graine dédiée : les tirages ne modifient pas ceux de la génération.
    - Les événements d'origine ne sont pas modifiés : on travaille sur des copies.
    - orphan_match_end SUPPRIME le match_start correspondant : il y a donc moins
      de lignes dans events.csv, sans que cela ajoute de ligne invalide (cf. README).

    Renvoie (événements modifiés, registre des anomalies).
    """
    rng = random.Random(seed)
    events = [dict(e, is_valid=True, anomaly_type=None) for e in events]
    registry = []

    def record(atype, table, record_id, field, original, injected):
        registry.append({
            "anomaly_id": f"A{len(registry) + 1:05d}",
            "anomaly_type": atype,
            "table": table,
            "record_id": record_id,
            "field": field,
            "original_value": original,
            "injected_value": injected,
        })

    # Pour chaque match_end : l'indice de son match_start (même session, juste avant)
    start_of = {}
    last_start = {}
    for i, e in enumerate(events):
        if e["event_type"] == "match_start":
            last_start[e["session_id"]] = i
        elif e["event_type"] == "match_end" and e["session_id"] in last_start:
            start_of[i] = last_start[e["session_id"]]

    # 1) Anomalies sur les événements
    n_anomalies = round(len(events) * anomaly_rate)
    selected = rng.sample(range(len(events)), k=n_anomalies)
    selected_set = set(selected)
    to_remove = set()     # match_start supprimés par orphan_match_end

    for i in selected:
        e = events[i]
        choices = [t for t, allowed in COMPATIBLE_EVENT_TYPES.items()
                   if allowed is None or e["event_type"] in allowed]
        # Un orphelin n'est possible que si son match_start existe et n'est pas lui-même visé
        j = start_of.get(i)
        if j is None or j in selected_set or j in to_remove:
            choices = [t for t in choices if t != "orphan_match_end"]
        # 50 % de chances pour une anomalie propre à ce type d'événement
        # (score, durée, achat, orphelin), sinon une anomalie générique
        specific = [t for t in choices if COMPATIBLE_EVENT_TYPES[t] is not None]
        generic = [t for t in choices if COMPATIBLE_EVENT_TYPES[t] is None]
        if specific and rng.random() < 0.5:
            atype = rng.choice(specific)
        else:
            atype = rng.choice(generic)

        if atype == "orphan_match_end":
            to_remove.add(j)
            record(atype, "events", e["event_id"], "removed_match_start",
                   events[j]["event_id"], None)
        else:
            if atype == "negative_latency":
                field, new = "latency_ms", -rng.randint(1, 500)
            elif atype == "negative_duration":
                field, new = "match_duration_s", -e["match_duration_s"]
            elif atype == "negative_score":
                field, new = "score", -max(1, e["score"])
            elif atype == "invalid_region":
                field, new = "region", rng.choice(INVALID_REGIONS)
            elif atype == "invalid_platform":
                field, new = "platform", rng.choice(INVALID_PLATFORMS)
            elif atype == "invalid_timestamp":
                field, new = "event_ts", rng.choice(INVALID_TIMESTAMPS)
            else:  # negative_purchase
                field, new = "amount_eur", -e["amount_eur"]
            record(atype, "events", e["event_id"], field, e[field], new)
            e[field] = new
        e["is_valid"] = False
        e["anomaly_type"] = atype

    # 2) Anomalies sur les joueurs : pseudo manquant
    if players is not None:
        for p in players:
            p["is_valid"] = True
            p["anomaly_type"] = None
        n_players = round(len(players) * anomaly_rate)
        for k in rng.sample(range(len(players)), k=n_players):
            p = players[k]
            record("missing_pseudo", "players", p["player_id"], "pseudo", p["pseudo"], "")
            p["pseudo"] = ""
            p["is_valid"] = False
            p["anomaly_type"] = "missing_pseudo"

    events = [e for i, e in enumerate(events) if i not in to_remove]
    return events, registry


def validate_event(event):
    """Contrôle qualité INDÉPENDANT du flag is_valid : renvoie la liste des règles
    violées par un événement (orphan_match_end demande le contexte de la session,
    il n'est pas détecté ici)."""
    problems = []
    if event["latency_ms"] is not None and event["latency_ms"] < 0:
        problems.append("negative_latency")
    if event["match_duration_s"] is not None and event["match_duration_s"] < 0:
        problems.append("negative_duration")
    if event["score"] is not None and event["score"] < 0:
        problems.append("negative_score")
    if event["amount_eur"] is not None and event["amount_eur"] < 0:
        problems.append("negative_purchase")
    if event["region"] not in REGIONS:
        problems.append("invalid_region")
    if event["platform"] not in PLATFORMS:
        problems.append("invalid_platform")
    try:
        datetime.fromisoformat(event["event_ts"])
    except (TypeError, ValueError):
        problems.append("invalid_timestamp")
    return problems
