-- KOOORA PRO canonical integration core (PostgreSQL 14+)
-- Apply once to a dedicated KOOORA database after backup.
BEGIN;
CREATE TABLE IF NOT EXISTS canonical_entity (
  id text PRIMARY KEY,
  entity_type text NOT NULL CHECK (entity_type IN ('league','team','player','fixture','event','lineup','statistics')),
  display_name text NOT NULL,
  attributes_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_canonical_entity_type ON canonical_entity(entity_type);
CREATE TABLE IF NOT EXISTS source_record (
  id text PRIMARY KEY,
  source text NOT NULL,
  entity_type text NOT NULL,
  external_id text NOT NULL,
  canonical_entity_id text REFERENCES canonical_entity(id),
  payload_json jsonb NOT NULL,
  payload_hash char(64) NOT NULL,
  first_seen_at timestamptz NOT NULL DEFAULT now(),
  last_seen_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(source, entity_type, external_id)
);
CREATE INDEX IF NOT EXISTS idx_source_record_canonical ON source_record(canonical_entity_id);
CREATE TABLE IF NOT EXISTS entity_link (
  id uuid PRIMARY KEY,
  canonical_entity_id text NOT NULL REFERENCES canonical_entity(id) ON DELETE CASCADE,
  source text NOT NULL,
  entity_type text NOT NULL,
  external_id text NOT NULL,
  link_method text NOT NULL CHECK (link_method IN ('provider_id','reviewed_manual')),
  confidence numeric(4,3) NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(source, entity_type, external_id)
);
CREATE TABLE IF NOT EXISTS sync_run (
  id uuid PRIMARY KEY,
  source text NOT NULL,
  entity_type text NOT NULL,
  status text NOT NULL CHECK (status IN ('running','succeeded','partial','failed')),
  started_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  fetched_count integer NOT NULL DEFAULT 0 CHECK (fetched_count >= 0),
  inserted_count integer NOT NULL DEFAULT 0 CHECK (inserted_count >= 0),
  updated_count integer NOT NULL DEFAULT 0 CHECK (updated_count >= 0),
  error_count integer NOT NULL DEFAULT 0 CHECK (error_count >= 0),
  cursor text,
  summary_json jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_sync_run_source_started ON sync_run(source, started_at DESC);
CREATE TABLE IF NOT EXISTS sync_error (
  id uuid PRIMARY KEY,
  sync_run_id uuid NOT NULL REFERENCES sync_run(id) ON DELETE CASCADE,
  source text NOT NULL,
  external_id text,
  error_code text NOT NULL,
  message text NOT NULL,
  payload_json jsonb,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_sync_error_run ON sync_error(sync_run_id);
COMMIT;
