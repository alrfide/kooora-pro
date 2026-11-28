-- KOOORA PRO Phase 5: rollback for 004_query_indexes.up.sql.
DROP INDEX IF EXISTS idx_users_active;
DROP INDEX IF EXISTS idx_matches_source_kickoff;
DROP INDEX IF EXISTS idx_community_votes_poll_option;
DROP INDEX IF EXISTS idx_community_reactions_post_reaction;
DROP INDEX IF EXISTS idx_favorites_entity_user;
