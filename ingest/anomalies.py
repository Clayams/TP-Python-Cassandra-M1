import random

ANOMALY_TYPES = [
    "negative_latency", "negative_duration", "negative_score",
    "invalid_region", "invalid_platform", "missing_pseudo",
    "invalid_timestamp", "negative_purchase", "orphan_match_end"
]

def inject_anomalies(events, anomaly_rate, seed):
    # TODO: reproducibly select events and inject one anomaly per selected event.
    # Return (altered_events, anomaly_registry).
    pass
