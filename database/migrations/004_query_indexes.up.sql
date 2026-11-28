-- KOOORA PRO Phase 5: covering indexes for the batched query paths.
-- These indexes let the notification fan-out, community reaction aggregation
-- and poll vote aggregation run with one query per request instead of one
-- query per row (no N+1). Paired with 004_query_indexes.down.sql.
CREATE INDEX IF NOT EXISTS idx_favorites_entity_user
    ON favorites(entity_type, entity_id, user_id);
CREATE INDEX IF NOT EXISTS idx_community_reactions_post_reaction
    ON community_reactions(post_id, reaction);
CREATE INDEX IF NOT EXISTS idx_community_votes_poll_option
    ON community_votes(poll_id, option_index);
CREATE INDEX IF NOT EXISTS idx_matches_source_kickoff
    ON matches(source, kickoff);
CREATE INDEX IF NOT EXISTS idx_users_active
    ON users(active);
