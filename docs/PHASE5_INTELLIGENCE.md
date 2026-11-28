# Phase 5 — Intelligence + Scouting

## Elo model (`services/api/elo.py`)

Chronological Elo from stored completed non-demo fixtures only
(`predictions.clean_fixtures` exclusions apply). Parameters, published
in every payload: initial rating 1500, K = 20, home advantage +60 Elo
points, logistic scale 400. 1X2 probabilities preserve the Elo expected
score exactly: the draw probability is the history's own draw
frequency, shrunk as the expected score moves away from 0.5, and
`P(home) + P(draw)/2 == expected score`.

Routes:
- `GET /api/ratings/elo` — full table (team, rating, matches counted,
  as-of date, provenance). `?league_id=` filters the history;
  `?home_id=&away_id=` returns a single Elo prediction.
- `GET /api/predictions/match?...&model=elo` — Elo probabilities
  through the existing prediction surface (default stays Poisson).

## Honest model comparison (`GET /api/predictions/compare`)

`predictions.evaluate_models` runs ONE walk-forward pass and scores
four models on the identical test set (the fixtures the Poisson model
can legally predict from their chronological prefix), updating every
model's state only after it predicts. Metrics: multiclass Brier, log
loss, accuracy. Models: `poisson`, `elo`, `league_frequency` (prefix
outcome frequencies, add-one smoothed), `home_win_prior` (prefix
home-win frequency on the home team, remainder split evenly). The
endpoint is cached like `/api/predictions/evaluate` (6 h evaluation
domain, history-fingerprint key). No model is favoured in reporting:
the numbers are published as measured.

Measured on the CC0 football.json import (7,082 records, 2022-23 →
2025-26, five leagues; shared test set of 6,902 predictions):

| Model | Brier | LogLoss | Accuracy |
|---|---|---|---|
| Poisson | 0.5942 | 0.9952 | 51.72% |
| Elo | 0.6049 | 1.0189 | 51.38% |
| League frequency | 0.6491 | 1.0728 | 43.83% |
| Home-win prior | 0.6505 | 1.0753 | 43.83% |

Elo beats both naive baselines and loses narrowly to Poisson on this
history. That is the result; it is reported, not tuned away.

## Leaderboards — one derivation path

`/api/stats/top-scorers` and `/api/stats/top-assists` now both derive
from the stored events (the records `/api/stats/rankings` counts) via
`services/api/player_leaderboards.py`. Goals = goal/penalty-goal events.
Assists = the `assist` name the source feed recorded on the goal event;
the primary events table has no assist column, so goal events are
enriched from the persisted canonical payload for the same event id
before counting. A goal with no recorded assist contributes none.
(Previously top-assists read a separate canonical aggregation while
top-scorers read events, and the surfaces disagreed / starved.)

## Scouting derivation fallback

Where the canonical import pipeline has not run (0 canonical player
entities), `ScoutingEngine.profiles()` and the `/api/catalog/players`
surfaces fall back to `services/api/derived_players.py`: profiles built
from the persisted lineups and named events already in the canonical
store — the same evidence the ratings engine reads. Identity is the
recorded (player name, team) pair, labelled
`derived-from-stored-lineups`, never presented as a canonical identity.
Appearances count only matches actually entered (starter or subbed
in). On the Phase 1 store snapshot: **0 → 3,534 profiles, 2,553
appearances**.

### What still cannot be populated — honestly

- **Per-90 statistics**: exact minutes played are not recorded by the
  source feed (only substitution events). All per-90 fields are
  `null` in derived profiles; nothing estimates minutes.
- **Age, market value, potential, injuries**: never inferred — the
  same refusal the canonical scouting code applies.
- **Canonical identity resolution**: derived (name, team) keys can
  split one player across teams (transfers) or merge namesakes on the
  same team. Canonical entities remain the correct long-term path;
  the derivation is a labelled bridge, not a replacement.
- **Team-level scouting reports** (`/api/scouting/teams/...`) still
  require a canonical team entity and are not served by the fallback.
