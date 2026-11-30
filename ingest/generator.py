import random
import uuid
from datetime import date, timedelta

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

def generate_events(players, days, target_events, rng, start_date):
    # TODO: generate coherent login -> 1..N matches -> logout sessions
    # TODO: model hour-of-day, weekends, regional latency, rare purchases,
    # platform-specific crashes and gradual dropout behaviour.
    pass

def generate_metrics(events, players, days, start_date):
    # TODO: aggregate by region/day/hour and compute players_online,
    # average latency and p95 latency.
    pass
