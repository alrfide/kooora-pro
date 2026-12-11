"""Supabase -> Neon delta cooperation (design: docs/DATABASE_COOPERATION.md).

Pure planning/encoding helpers for the one-way replica sync that
activates 2027-01-01 when Neon unfreezes. Nothing here opens a
database connection: callers fetch changed rows from the primary
(Supabase, sole writer) and apply them to the replica (Neon).
Keeping the logic pure makes it unit-testable during the egress
diet, when touching either live database in bulk is forbidden.

Watermarks: canonical_entity.updated_at and
source_record.last_seen_at are epoch seconds bumped on every
upsert, so "changed since watermark" is a single indexed range
read per table. Deletes do not occur in either table today
(upsert-only writers); if that ever changes, tombstones must be
added before this sync can be trusted for failover.
"""
from __future__ import annotations

import gzip
import hashlib
import json

# Tables replicated, with the column that acts as change watermark.
REPLICATED_TABLES = {
    "canonical_entity": "updated_at",
    "source_record": "last_seen_at",
    "entity_link": "created_at",
    "hub_transfers": "created_at",
}

# Egress guard: a single delta batch must stay far below the
# ~183 MB/day pace that keeps Supabase under 5.5 GB/month.
# 8 MB compressed per weekly run is ~1.1 MB/day amortised.
MAX_BATCH_BYTES = 8 * 1024 * 1024


def plan_delta(rows, watermark):
    """Rows changed strictly after *watermark*, oldest first.

    *rows* are dicts carrying the table's watermark column under
    the key ``_watermark`` (callers alias it in SQL). Returns
    (batch, new_watermark); new_watermark never moves backwards.
    """
    changed = [r for r in rows if int(r.get("_watermark") or 0) > int(watermark)]
    changed.sort(key=lambda r: int(r["_watermark"]))
    new_watermark = int(watermark)
    if changed:
        new_watermark = max(new_watermark, int(changed[-1]["_watermark"]))
    return changed, new_watermark


def encode_batch(table, rows, from_watermark, to_watermark):
    """Serialize one table delta as gzipped JSON lines + checksum.

    The header line carries table/watermarks/row-count so the
    applier can verify completeness before touching the replica.
    Raises ValueError if the compressed batch exceeds the egress
    cap -- split by watermark window instead of shipping fat.
    """
    if table not in REPLICATED_TABLES:
        raise ValueError(f"table not replicated: {table}")
    header = {"table": table, "from": int(from_watermark),
              "to": int(to_watermark), "rows": len(rows)}
    lines = [json.dumps(header, ensure_ascii=False, sort_keys=True)]
    lines.extend(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows)
    raw = ("\n".join(lines) + "\n").encode("utf-8")
    blob = gzip.compress(raw, compresslevel=9)
    if len(blob) > MAX_BATCH_BYTES:
        raise ValueError(
            f"delta batch for {table} is {len(blob)} bytes compressed, "
            f"over the {MAX_BATCH_BYTES}-byte egress cap; split the window")
    return blob, hashlib.sha256(blob).hexdigest()


def decode_batch(blob, expected_sha256=None):
    """Verify and unpack a batch produced by encode_batch."""
    digest = hashlib.sha256(blob).hexdigest()
    if expected_sha256 and digest != expected_sha256:
        raise ValueError("delta batch checksum mismatch; refusing to apply")
    lines = gzip.decompress(blob).decode("utf-8").splitlines()
    if not lines:
        raise ValueError("empty delta batch")
    header = json.loads(lines[0])
    rows = [json.loads(line) for line in lines[1:] if line.strip()]
    if header.get("rows") != len(rows):
        raise ValueError(
            f"delta batch row count mismatch: header {header.get('rows')} "
            f"vs {len(rows)} rows; refusing to apply")
    return header, rows
