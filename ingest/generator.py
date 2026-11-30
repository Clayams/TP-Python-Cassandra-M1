import random
from datetime import date

def generate_players(number_of_players, rng, start_date):
    # TODO: UUID, pseudo, country, region, platform, signup_date, segment
    pass

def generate_events(players, days, target_events, rng, start_date):
    # TODO: generate coherent login -> 1..N matches -> logout sessions
    # TODO: model hour-of-day, weekends, regional latency, rare purchases,
    # platform-specific crashes and gradual dropout behaviour.
    pass

def generate_metrics(events, players, days, start_date):
    # TODO: aggregate by region/day/hour and compute players_online,
    # average latency and p95 latency.
    pass
