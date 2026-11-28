-- KOOORA PRO — rollback for 001_canonical_core.up.sql.
-- Order is reverse dependency order. kooora_schema_migrations is intentionally
-- left in place: it is owned by database/migrate.py, not by a migration.
DROP TABLE IF EXISTS sync_error;
DROP TABLE IF EXISTS entity_link;
DROP TABLE IF EXISTS source_record;
DROP TABLE IF EXISTS sync_run;
DROP TABLE IF EXISTS canonical_entity;
