-- KOOORA PRO — rollback for 003_primary_store.up.sql.
-- Reverse dependency order: dependent community/premium rows go before users,
-- and events go before matches. Indexes are dropped with their tables.
-- kooora_schema_migrations is owned by database/migrate.py and is preserved.
DROP TABLE IF EXISTS editorial_reports;
DROP TABLE IF EXISTS community_moderation_log;
DROP TABLE IF EXISTS community_hidden_content;
DROP TABLE IF EXISTS community_mutes;
DROP TABLE IF EXISTS community_blocks;
DROP TABLE IF EXISTS community_reports;
DROP TABLE IF EXISTS community_chat_messages;
DROP TABLE IF EXISTS community_player_ratings;
DROP TABLE IF EXISTS community_votes;
DROP TABLE IF EXISTS community_polls;
DROP TABLE IF EXISTS community_follows;
DROP TABLE IF EXISTS community_reactions;
DROP TABLE IF EXISTS community_likes;
DROP TABLE IF EXISTS community_comments;
DROP TABLE IF EXISTS community_posts;
DROP TABLE IF EXISTS payment_events;
DROP TABLE IF EXISTS subscriptions;
DROP TABLE IF EXISTS push_subscriptions;
DROP TABLE IF EXISTS notifications;
DROP TABLE IF EXISTS notification_preferences;
DROP TABLE IF EXISTS favorites;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS audit;
DROP TABLE IF EXISTS events;
DROP TABLE IF EXISTS matches;
DROP TABLE IF EXISTS teams;
DROP TABLE IF EXISTS leagues;
