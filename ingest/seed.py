import argparse
import os
import csv
import random
import time
from datetime import date
from ingest.generator import generate_players, generate_events, generate_metrics
from ingest.anomalies import inject_anomalies
from ingest.statistics import print_statistics

def parse_args():
    parser = argparse.ArgumentParser(description="Telemetry generator")
    parser.add_argument("--players", type=int, default=300)
    parser.add_argument("--days", type=int, default=21)
    parser.add_argument("--events", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--anomaly-rate", type=float, default=0.05)
    parser.add_argument("--output", default="data")
    return parser.parse_args()

def write_csv(path, rows):
    if not rows:
        return
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    args = parse_args()
    rng = random.Random(args.seed)
    start_date = date(2026, 11, 1)
    start = time.perf_counter()
    players = generate_players(args.players, rng, start_date)
    events = generate_events(players, args.days, args.events, rng, start_date)
    metrics = generate_metrics(events, players, args.days, start_date)
    events, anomalies = inject_anomalies(events, args.anomaly_rate, args.seed + 1)
    # TODO: export four CSV files
    # TODO: print stats and elapsed time
    pass

if __name__ == "__main__":
    main()
