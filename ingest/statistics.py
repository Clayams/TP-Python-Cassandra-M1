import math
from collections import Counter

# Remarque : ce fichier s'appelle statistics.py comme le module standard de Python.
# Pour éviter toute confusion d'import, les calculs sont faits « à la main ».


def describe(values):
    """Moyenne, écart-type de POPULATION, min, max, médiane."""
    values = [v for v in values if v is not None]
    if not values:
        return {"count": 0, "mean": None, "std": None, "min": None, "max": None, "median": None}
    n = len(values)
    mean = sum(values) / n
    std = math.sqrt(sum((v - mean) ** 2 for v in values) / n)   # divisé par n (population)
    ordered = sorted(values)
    middle = n // 2
    median = ordered[middle] if n % 2 == 1 else (ordered[middle - 1] + ordered[middle]) / 2
    return {"count": n, "mean": mean, "std": std, "min": ordered[0], "max": ordered[-1],
            "median": median}


def _counts(rows, key):
    c = Counter(r[key] for r in rows)
    total = len(rows)
    return ", ".join(f"{k}={v} ({v / total:.0%})" for k, v in sorted(c.items(), key=lambda kv: str(kv[0])))


def _line(label, stats, unit):
    if stats["count"] == 0:
        print(f"  {label:<22} (aucune valeur)")
        return
    print(f"  {label:<22} {stats['mean']:>9.1f} {stats['std']:>9.1f} {stats['min']:>9} "
          f"{stats['max']:>9} {stats['median']:>9.1f}  {unit}")


def print_statistics(players, events, metrics, anomalies, generation_seconds):
    print("=" * 78)
    print("VOLUME")
    print(f"  joueurs : {len(players)} · événements : {len(events)} · "
          f"lignes de métriques : {len(metrics)} · anomalies : {len(anomalies)}")
    print(f"  durée de génération : {generation_seconds:.2f} s")

    print("\nPROFILS JOUEURS")
    print(f"  régions     : {_counts(players, 'region')}")
    print(f"  plateformes : {_counts(players, 'platform')}")
    print(f"  segments    : {_counts(players, 'segment')}")

    print("\nÉVÉNEMENTS PAR TYPE")
    for event_type, n in Counter(e["event_type"] for e in events).most_common():
        print(f"  {event_type:<12} {n:>7}")

    valid = [e for e in events if e.get("is_valid", True)]
    invalid_players = sum(1 for p in players if not p.get("is_valid", True))
    print("\nVALIDITÉ")
    print(f"  événements valides   : {len(valid)} / {len(events)} "
          f"({len(events) - len(valid)} invalides)")
    print(f"  joueurs invalides    : {invalid_players}")
    if anomalies:
        print("  anomalies par type   : " + ", ".join(
            f"{k}={v}" for k, v in sorted(Counter(a["anomaly_type"] for a in anomalies).items())))

    print("\nSTATISTIQUES DESCRIPTIVES (événements valides uniquement)")
    print(f"  {'':<22} {'moyenne':>9} {'écart-t.':>9} {'min':>9} {'max':>9} {'médiane':>9}")
    _line("latence", describe(e["latency_ms"] for e in valid), "ms")
    _line("durée des parties", describe(e["match_duration_s"] for e in valid
                                        if e["event_type"] == "match_end"), "s")
    _line("score", describe(e["score"] for e in valid if e["event_type"] == "match_end"), "pts")
    _line("joueurs en ligne / h", describe(m["players_online"] for m in metrics), "")

    print("\n  latence moyenne par région : " + ", ".join(
        f"{r}={describe(e['latency_ms'] for e in valid if e['region'] == r)['mean']:.0f} ms"
        for r in sorted({e["region"] for e in valid})))
    starts = Counter(e["platform"] for e in valid if e["event_type"] == "match_start")
    crashes = Counter(e["platform"] for e in valid if e["event_type"] == "crash")
    print("  taux de crash par partie   : " + ", ".join(
        f"{p}={crashes[p] / starts[p]:.1%}" for p in sorted(starts)))
    print("=" * 78)
