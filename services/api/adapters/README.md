# Canonical integration adapters

These adapters normalize the real model/DTO shapes found in the preserved source trees:

- OpenMatchroom Django `Match`, `Team`, `Player`, `Event` model serialization.
- Football Portal `Fixture` DTO (the output shape of `mapFixture`).
- Raw API-Football v3 fixture payloads (the input shape used by Football Portal mappers).

Canonical IDs are source-qualified (`open-matchroom:mt_…`, `football-portal:123`, etc.) to avoid collisions. Entity linking across providers is a separate, explicit reconciliation operation; names are never treated as a guaranteed unique key. The field authority matrix is in `SOURCE_AUTHORITY`. The adapter does not claim to have performed a network sync or altered upstream data.

Run adapter tests with `python -m unittest discover -s tests -v`.
