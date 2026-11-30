# Atelier – génération de télémétrie (starter étudiant)

Python 3.9+. Pas de Cassandra dans cette séance.

## Lancement
```bash
python -m ingest.seed --players 300 --days 21 --events 20000 --seed 42 --anomaly-rate 0.05
```

Les fonctions du starter sont volontairement incomplètes. Travaillez en suivant les checkpoints du cours. Les signatures et le CLI sont fournis pour vous aider.

## Livrables
CSV `players`, `events`, `metrics`, registre d'anomalies; statistiques; README documentant les distributions et anomalies.
