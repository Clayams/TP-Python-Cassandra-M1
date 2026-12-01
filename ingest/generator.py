import math
import random
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

# Répartitions : 
#-------
REGIONS = ["EU", "NA", "ASIA", "SA", "OCE"]
REGION_WEIGHTS = [45, 25, 15, 10, 5]
COUNTRIES = {
    "EU": ["FR", "DE", "ES", "IT", "GB"],
    "NA": ["US", "CA", "MX"],
    "ASIA": ["JP", "KR", "IN", "SG"],
    "SA": ["BR", "AR", "CL"],
    "OCE": ["AU", "NZ"]
}
#-------
PLATFORMS = ["PC", "console", "mobile"]
PLATFORM_WEIGHTS = [40, 40, 20]
#-------
SEGMENTS = ["fidèle", "occasionnel", "décrocheur"]
SEGMENT_WEIGHTS = [50, 25, 25]
#-------

def generate_players(number_of_players, rng, start_date):
    players = []
    segments = rng.choices(SEGMENTS, weights=SEGMENT_WEIGHTS, k=number_of_players) 
    for i in range(number_of_players):
        region = rng.choices(REGIONS, weights=REGION_WEIGHTS) [0]
        players.append({
            "player_id": str(uuid.UUID(int=rng.getrandbits(128), version=4)),
            "pseudo": f"Player{i:04d}",
            "country": rng.choice(COUNTRIES[region]),
            "region": region, 
            "platform" : rng.choices(PLATFORMS, weights=PLATFORM_WEIGHTS) [0],
            "signup_date": (start_date - timedelta(days=rng.randint(1, 365))).isoformat(),
            "segment": segments[i],
        })
    return players

# ---------------------------------------------------------------------------
# Étape 3 : paramètres des événements
# ---------------------------------------------------------------------------

# Décalage horaire de chaque région par rapport à UTC (simplifié, heure de novembre).
# L'heure de début de session est tirée en heure LOCALE puis convertie en UTC.
UTC_OFFSETS = {"EU": 1, "NA": -5, "ASIA": 8, "SA": -3, "OCE": 11}

# Poids de début de session selon l'heure locale (0h -> 23h) :
# peu d'activité la nuit, modérée en journée, pic de 18h à 23h.
HOUR_WEIGHTS = [
    2, 1, 1, 0.5, 0.5, 0.5,     # 0h - 5h
    1, 2, 3, 3, 3, 4,           # 6h - 11h
    5, 5, 4, 4, 5, 7,           # 12h - 17h
    12, 15, 17, 18, 15, 8,      # 18h - 23h  <- pic du soir
]
WEEKEND_AFTERNOON_BONUS = 1.8   # le week-end, 13h-17h est plus chargé

# Probabilité de jouer un jour donné, selon le segment
DAILY_PLAY_PROBA = {"fidèle": 0.80, "occasionnel": 0.35, "décrocheur": 0.75}
# Multiplicateur le week-end (les occasionnels jouent surtout le week-end)
WEEKEND_PLAY_BONUS = {"fidèle": 1.15, "occasionnel": 1.6, "décrocheur": 1.15}
# Nombre de parties par session : (minimum, maximum)
MATCHES_PER_SESSION = {"fidèle": (1, 5), "occasionnel": (1, 3), "décrocheur": (1, 4)}

# Latence par région : (moyenne en ms, écart-type) -> tirée avec random.gauss
LATENCY_BY_REGION = {"EU": (40, 10), "NA": (50, 12), "ASIA": (80, 20),
                     "SA": (95, 25), "OCE": (110, 25)}
# Le mobile passe par la 4G / le Wi-Fi : plus lent
LATENCY_PLATFORM_FACTOR = {"PC": 1.0, "console": 1.1, "mobile": 1.3}

# Probabilité de crash PAR PARTIE : nettement plus fréquent sur mobile
CRASH_RATE = {"PC": 0.010, "console": 0.008, "mobile": 0.040}

# Modes de jeu et durée d'une partie : (moyenne en s, écart-type)
GAME_MODES = ["ranked", "quick", "coop"]
GAME_MODE_WEIGHTS = [35, 45, 20]
MATCH_DURATION = {"ranked": (22 * 60, 5 * 60), "quick": (9 * 60, 2 * 60), "coop": (18 * 60, 4 * 60)}

# Achats rares : probabilité d'un achat en fin de session, et montants possibles
PURCHASE_RATE = {"fidèle": 0.06, "occasionnel": 0.03, "décrocheur": 0.02}
PURCHASE_AMOUNTS = [0.99, 2.99, 4.99, 9.99, 19.99]
PURCHASE_WEIGHTS = [30, 25, 25, 15, 5]


# ---------------------------------------------------------------------------
# Étape 3 : petites fonctions utilitaires
# ---------------------------------------------------------------------------

def make_uuid(rng):
    """UUID reproductible : tiré avec rng, contrairement à uuid.uuid4()."""
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def make_profile(rng, player, days):
    """Infos INTERNES à la simulation, gardées hors du joueur
    (sinon elles apparaîtraient comme colonnes dans players.csv)."""
    profile = {
        "skill": rng.gauss(1000, 150),                      # niveau de base
        "favorite_mode": rng.choices(GAME_MODES, weights=GAME_MODE_WEIGHTS)[0],
        "dropout_day": None,
    }
    if player["segment"] == "décrocheur":
        # Dernier jour joué au plus tard 5 jours avant la fin :
        # la cible du churn (« aucune session sur les 5 derniers jours ») sera vraie.
        latest = max(1, days - 5)
        earliest = min(latest, int(days * 0.4))
        profile["dropout_day"] = rng.randint(earliest, latest)
    return profile


def decline(profile, day_index):
    """0 au début de la période, 1 le jour où le décrocheur arrête."""
    if profile["dropout_day"] is None:
        return 0.0
    return min(1.0, day_index / profile["dropout_day"])


def play_probability(player, profile, day_index, weekend):
    segment = player["segment"]
    if segment == "décrocheur" and day_index >= profile["dropout_day"]:
        return 0.0                                          # il a arrêté de jouer
    p = DAILY_PLAY_PROBA[segment] * (1 - decline(profile, day_index))
    if weekend:
        p *= WEEKEND_PLAY_BONUS[segment]
    return min(p, 0.95)


def session_start_utc(rng, region, day_date, weekend):
    """Tire une heure de début en heure LOCALE, puis la convertit en UTC."""
    weights = list(HOUR_WEIGHTS)
    if weekend:
        for hour in range(13, 18):
            weights[hour] *= WEEKEND_AFTERNOON_BONUS
    hour = rng.choices(range(24), weights=weights)[0]
    local = datetime(day_date.year, day_date.month, day_date.day,
                     hour, rng.randint(0, 59), rng.randint(0, 59), tzinfo=timezone.utc)
    return local - timedelta(hours=UTC_OFFSETS[region])


def draw_latency(rng, player, profile, day_index):
    mean, std = LATENCY_BY_REGION[player["region"]]
    mean *= LATENCY_PLATFORM_FACTOR[player["platform"]]
    # Les décrocheurs subissent une latence qui se dégrade : un signal pour le churn
    mean *= 1 + 0.5 * decline(profile, day_index)
    return max(5, round(rng.gauss(mean, std)))             # bornage : jamais < 5 ms


def draw_match_duration(rng, mode):
    mean, std = MATCH_DURATION[mode]
    return min(3600, max(180, round(rng.gauss(mean, std))))  # entre 3 min et 1 h


def draw_score(rng, player, profile, day_index):
    segment = player["segment"]
    if segment == "fidèle":
        trend = 5 * day_index                               # progresse
    elif segment == "occasionnel":
        trend = 0                                           # stable
    else:
        trend = -150 * decline(profile, day_index)          # s'effrite
    return max(0, round(rng.gauss(profile["skill"] + trend, 120)))


# ---------------------------------------------------------------------------
# Étape 3 : simulation d'une session
# ---------------------------------------------------------------------------

def simulate_session(rng, player, profile, day_index, start, weekend):
    """Renvoie (liste d'événements, heure de fin) :
    login -> 1 à N fois (match_start -> match_end) -> achat éventuel -> logout.
    Un crash interrompt la session : pas de logout."""
    session_id = make_uuid(rng)
    events = []
    t = start

    def emit(event_type, mode=None, duration=None, score=None, amount=None):
        # Tous les événements ont exactement les mêmes clés (important pour le CSV)
        events.append({
            "event_id": make_uuid(rng),
            "player_id": player["player_id"],
            "session_id": session_id,
            "day": t.date().isoformat(),                    # jour UTC
            "event_ts": t.isoformat(timespec="seconds"),    # ex. 2026-11-01T19:42:10+00:00
            "event_type": event_type,
            "game_mode": mode,
            "match_duration_s": duration,
            "score": score,
            "amount_eur": amount,
            "latency_ms": draw_latency(rng, player, profile, day_index),
            "region": player["region"],
            "platform": player["platform"],
        })

    emit("login")

    low, high = MATCHES_PER_SESSION[player["segment"]]
    n_matches = rng.randint(low, high)
    if player["segment"] == "décrocheur":
        n_matches = max(1, round(n_matches * (1 - decline(profile, day_index))))

    for _ in range(n_matches):
        t += timedelta(seconds=rng.randint(30, 300))        # attente avant la partie
        if rng.random() < 0.6:
            mode = profile["favorite_mode"]
        else:
            mode = rng.choices(GAME_MODES, weights=GAME_MODE_WEIGHTS)[0]
        duration = draw_match_duration(rng, mode)
        emit("match_start", mode=mode)

        if rng.random() < CRASH_RATE[player["platform"]]:
            played = round(duration * rng.uniform(0.1, 0.9))  # crash en pleine partie
            t += timedelta(seconds=played)
            emit("crash", mode=mode, duration=played)
            return events, t                                # session interrompue

        t += timedelta(seconds=duration)
        emit("match_end", mode=mode, duration=duration,
             score=draw_score(rng, player, profile, day_index))

    if rng.random() < PURCHASE_RATE[player["segment"]]:
        t += timedelta(seconds=rng.randint(20, 120))
        emit("purchase", amount=rng.choices(PURCHASE_AMOUNTS, weights=PURCHASE_WEIGHTS)[0])

    t += timedelta(seconds=rng.randint(10, 90))
    emit("logout")
    return events, t


def simulate_all(players, profiles, days, rng, start_date, intensity):
    events = []
    for player in players:
        profile = profiles[player["player_id"]]
        last_end = None                     # pour que 2 sessions ne se chevauchent pas
        for day_index in range(days):
            day_date = start_date + timedelta(days=day_index)
            weekend = day_date.weekday() >= 5               # samedi = 5, dimanche = 6
            if rng.random() >= play_probability(player, profile, day_index, weekend):
                continue                                    # ne joue pas ce jour-là

            # 1 session, parfois 2 ou 3 (plus souvent le week-end)
            base = rng.choices([1, 2, 3], weights=[65, 25, 10] if weekend else [80, 17, 3])[0]
            # intensity > 1 seulement s'il faut plus d'événements pour atteindre --events
            n_sessions = int(base * intensity)
            if rng.random() < base * intensity - n_sessions:
                n_sessions += 1

            starts = sorted(session_start_utc(rng, player["region"], day_date, weekend)
                            for _ in range(n_sessions))
            for start in starts:
                if last_end is not None and start < last_end:
                    start = last_end + timedelta(minutes=rng.randint(15, 60))
                session_events, last_end = simulate_session(
                    rng, player, profile, day_index, start, weekend)
                events.extend(session_events)
    return events


def generate_events(players, days, target_events, rng, start_date):
    profiles = {p["player_id"]: make_profile(rng, p, days) for p in players}

    # On simule ; s'il manque des événements pour atteindre target_events,
    # on augmente le nombre de sessions et on recommence.
    intensity = 1.0
    for _ in range(10):
        events = simulate_all(players, profiles, days, rng, start_date, intensity)
        if len(events) >= target_events:
            break
        intensity *= 1.1 * target_events / max(1, len(events))

    events.sort(key=lambda e: e["event_ts"])                # ordre chronologique
    return events

# ---------------------------------------------------------------------------
# Étape 4 : métriques serveur (région x jour x heure)
# ---------------------------------------------------------------------------

def percentile(values, q):
    """Percentile par la méthode du rang le plus proche (q entre 0 et 1).
    Ex. p95 : la plus petite valeur telle que 95 % des valeurs sont <= elle."""
    ordered = sorted(values)
    rank = math.ceil(q * len(ordered))
    return ordered[max(0, rank - 1)]


def generate_metrics(events, players, days, start_date):
    """Agrège les événements par (région, jour UTC, heure UTC).

    Approximations (documentées dans le README) :
      - players_online = nombre de joueurs DISTINCTS ayant émis au moins un
        événement dans l'heure (on ne mesure pas une présence continue) ;
      - seules les heures où il s'est passé quelque chose ont une ligne ;
      - calculé sur les données propres, AVANT l'injection des anomalies.
    """
    online = defaultdict(set)        # (region, day, hour) -> ensemble de player_id
    latencies = defaultdict(list)    # (region, day, hour) -> liste de latences
    for e in events:
        hour = datetime.fromisoformat(e["event_ts"]).hour
        key = (e["region"], e["day"], hour)
        online[key].add(e["player_id"])
        latencies[key].append(e["latency_ms"])

    metrics = []
    for region, day, hour in sorted(online):
        values = latencies[(region, day, hour)]
        metrics.append({
            "region": region,
            "day": day,
            "hour": hour,
            "players_online": len(online[(region, day, hour)]),
            "avg_latency_ms": round(sum(values) / len(values), 1),
            "p95_latency_ms": percentile(values, 0.95),
        })
    return metrics
