import argparse
import os
import csv
import random
import time
from datetime import date
from ingest.generator import generate_players, generate_events, generate_metrics
from ingest.anomalies import inject_anomalies, ANOMALY_FIELDS
from ingest.statistics import print_statistics

def parse_args():
    parser = argparse.ArgumentParser(description="Telemetry generator")
    parser.add_argument("--players", type=int, default=300)
    parser.add_argument("--days", type=int, default=21)
    parser.add_argument("--events", type=int, default=20000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--anomaly-rate", type=float, default=0.05)
    parser.add_argument("--output", default="data")
    args = parser.parse_args()
    if args.players < 1:
        parser.error("--players doit être >= 1")
    if args.days < 6:
        parser.error("--days doit être >= 6 (le décrochage se mesure sur les 5 derniers jours)")
    if not 0 <= args.anomaly_rate <= 1:
        parser.error("--anomaly-rate doit être entre 0 et 1")
    return args

def write_csv(path, rows, fieldnames=None):
    # fieldnames permet d'écrire l'en-tête même si la liste est vide
    # (ex. anomalies.csv avec --anomaly-rate 0)
    if not rows and fieldnames is None:
        return
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames or list(rows[0]))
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
    events, anomalies = inject_anomalies(events, args.anomaly_rate, args.seed + 1, players=players)
    generation_seconds = time.perf_counter() - start

    t_export = time.perf_counter()
    write_csv(os.path.join(args.output, "players.csv"), players)
    write_csv(os.path.join(args.output, "events.csv"), events)
    write_csv(os.path.join(args.output, "metrics.csv"), metrics)
    write_csv(os.path.join(args.output, "anomalies.csv"), anomalies, fieldnames=ANOMALY_FIELDS)
    export_seconds = time.perf_counter() - t_export

    print(f"Graine {args.seed} · {args.players} joueurs · {args.days} jours à partir du "
          f"{start_date.isoformat()} · taux d'anomalies {args.anomaly_rate:.0%}")
    print_statistics(players, events, metrics, anomalies, generation_seconds)
    print(f"CSV écrits dans {args.output}/ (players, events, metrics, anomalies) "
          f"en {export_seconds:.2f} s · total {time.perf_counter() - start:.2f} s")
    if len(events) < args.events:
        print(f"⚠ {len(events)} événements, moins que les {args.events} demandés")

if __name__ == "__main__":
    main()
