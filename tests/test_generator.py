"""Tests du générateur de télémétrie. Lancer depuis la racine du dépôt :
    python -m pytest
"""
import csv
import random
from collections import defaultdict
from datetime import date, datetime

import pytest

from ingest.anomalies import ANOMALY_TYPES, inject_anomalies, validate_event
from ingest.generator import (PLATFORMS, REGIONS, SEGMENTS, generate_events,
                              generate_metrics, generate_players)
from ingest.seed import write_csv
from ingest.statistics import describe

START = date(2026, 11, 1)
N_PLAYERS, DAYS, TARGET = 300, 21, 20000


def build(seed=42, n_players=N_PLAYERS, days=DAYS, target=TARGET):
    rng = random.Random(seed)
    players = generate_players(n_players, rng, START)
    events = generate_events(players, days, target, rng, START)
    return players, events


@pytest.fixture(scope="module")
def dataset():
    players, events = build()
    metrics = generate_metrics(events, players, DAYS, START)
    return players, events, metrics


# --- Population -------------------------------------------------------------

def test_population_size(dataset):
    players, _, _ = dataset
    assert len(players) == N_PLAYERS
    assert len({p["player_id"] for p in players}) == N_PLAYERS      # UUID uniques
    assert len({p["pseudo"] for p in players}) == N_PLAYERS         # pseudos uniques


def test_player_values(dataset):
    players, _, _ = dataset
    for p in players:
        assert p["region"] in REGIONS
        assert p["platform"] in PLATFORMS
        assert p["segment"] in SEGMENTS
        assert date.fromisoformat(p["signup_date"]) < START


def test_dropout_share(dataset):
    players, _, _ = dataset
    share = sum(p["segment"] == "décrocheur" for p in players) / len(players)
    assert 0.20 <= share <= 0.30


# --- Reproductibilité -------------------------------------------------------

def test_reproducibility():
    assert build(seed=42) == build(seed=42)
    assert build(seed=42) != build(seed=43)


def test_anomalies_reproducibility(dataset):
    _, events, _ = dataset
    assert inject_anomalies(events, 0.05, 43) == inject_anomalies(events, 0.05, 43)


# --- Événements -------------------------------------------------------------

def test_minimum_event_volume(dataset):
    _, events, _ = dataset
    assert len(events) >= TARGET


def test_higher_target_is_reached():
    _, events = build(n_players=50, days=10, target=8000)
    assert len(events) >= 8000


def test_event_values(dataset):
    _, events, _ = dataset
    for e in events:
        assert e["region"] in REGIONS
        assert e["platform"] in PLATFORMS
        assert validate_event(e) == []                  # aucune anomalie avant injection


def test_same_columns_everywhere(dataset):
    _, events, _ = dataset
    assert len({tuple(e) for e in events}) == 1         # indispensable pour le CSV


def test_session_chronology(dataset):
    _, events, _ = dataset
    sessions = defaultdict(list)
    for e in events:
        sessions[e["session_id"]].append(e)
    for session in sessions.values():
        types = [e["event_type"] for e in session]
        stamps = [e["event_ts"] for e in session]
        assert types[0] == "login"
        assert types[-1] in ("logout", "crash")         # crash = session interrompue
        assert stamps == sorted(stamps)
        # alternance stricte match_start -> (match_end | crash)
        matches = [t for t in types if t in ("match_start", "match_end", "crash")]
        assert matches[0::2] == ["match_start"] * len(matches[0::2])
        assert all(t in ("match_end", "crash") for t in matches[1::2])
        assert "crash" not in types[:-1]                # rien après un crash


def test_sessions_do_not_overlap(dataset):
    _, events, _ = dataset
    spans = defaultdict(list)
    sessions = defaultdict(list)
    for e in events:
        sessions[e["session_id"]].append(e["event_ts"])
    owner = {e["session_id"]: e["player_id"] for e in events}
    for sid, stamps in sessions.items():
        spans[owner[sid]].append((min(stamps), max(stamps)))
    for player_spans in spans.values():
        player_spans.sort()
        for (_, end), (next_start, _) in zip(player_spans, player_spans[1:]):
            assert next_start > end


def test_dropouts_stop_before_last_five_days(dataset):
    players, events, _ = dataset
    last_session = {}
    for e in events:
        if e["event_type"] == "login":
            last_session[e["player_id"]] = max(last_session.get(e["player_id"], ""), e["event_ts"])
    limit = datetime(2026, 11, 1 + DAYS - 5).isoformat()
    for p in players:
        if p["segment"] == "décrocheur" and p["player_id"] in last_session:
            assert last_session[p["player_id"]] < limit


# --- Métriques --------------------------------------------------------------

def test_metrics(dataset):
    _, events, metrics = dataset
    assert metrics
    keys = [(m["region"], m["day"], m["hour"]) for m in metrics]
    assert len(keys) == len(set(keys))                  # une ligne par région/jour/heure
    for m in metrics:
        assert m["region"] in REGIONS
        assert 0 <= m["hour"] <= 23
        assert m["players_online"] >= 1
        assert m["p95_latency_ms"] >= 5
    # Chaque joueur actif dans une heure est compté une seule fois
    assert sum(m["players_online"] for m in metrics) <= len(events)


# --- Anomalies --------------------------------------------------------------

def test_anomaly_injection(dataset):
    players, events, _ = dataset
    players = [dict(p) for p in players]
    altered, registry = inject_anomalies(events, 0.05, 43, players=players)

    event_anomalies = [a for a in registry if a["table"] == "events"]
    player_anomalies = [a for a in registry if a["table"] == "players"]
    assert len(event_anomalies) == round(len(events) * 0.05)
    assert len(player_anomalies) == round(len(players) * 0.05)
    assert {a["anomaly_type"] for a in registry} <= set(ANOMALY_TYPES)

    # Chaque événement invalide est dans le registre, et inversement
    invalid_ids = {e["event_id"] for e in altered if not e["is_valid"]}
    assert invalid_ids == {a["record_id"] for a in event_anomalies}

    # Le contrôle qualité retrouve chaque anomalie (sauf l'orphelin, qui dépend de la session)
    by_id = {e["event_id"]: e for e in altered}
    for a in event_anomalies:
        if a["anomaly_type"] != "orphan_match_end":
            assert a["anomaly_type"] in validate_event(by_id[a["record_id"]])

    # orphan_match_end : le match_start a bien disparu
    remaining = {e["event_id"] for e in altered}
    orphans = [a for a in event_anomalies if a["anomaly_type"] == "orphan_match_end"]
    assert len(altered) == len(events) - len(orphans)
    assert all(a["original_value"] not in remaining for a in orphans)

    # Pseudo manquant
    assert sum(p["pseudo"] == "" for p in players) == len(player_anomalies)


def test_original_events_untouched(dataset):
    _, events, _ = dataset
    before = [dict(e) for e in events]
    inject_anomalies(events, 0.05, 43)
    assert events == before


def test_zero_anomaly_rate(dataset):
    _, events, _ = dataset
    altered, registry = inject_anomalies(events, 0, 43)
    assert registry == []
    assert all(e["is_valid"] for e in altered)


# --- Statistiques et export -------------------------------------------------

def test_describe():
    stats = describe([2, 4, 4, 4, 5, 5, 7, 9])
    assert stats["mean"] == 5
    assert stats["std"] == 2                            # écart-type de population
    assert (stats["min"], stats["max"], stats["median"]) == (2, 9, 4.5)
    assert describe([])["count"] == 0


def test_write_csv_roundtrip(tmp_path):
    rows = [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]
    path = tmp_path / "sub" / "out.csv"
    write_csv(str(path), rows)
    with open(path, encoding="utf-8") as f:
        assert list(csv.DictReader(f)) == [{"a": "1", "b": "x"}, {"a": "2", "b": "y"}]


def test_write_csv_empty_with_header(tmp_path):
    path = tmp_path / "empty.csv"
    write_csv(str(path), [], fieldnames=["x", "y"])
    assert path.read_text(encoding="utf-8").strip() == "x,y"
