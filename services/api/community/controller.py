"""Versioned controllers for the community domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_community_chat_match_id_messages_get = compat('/api/v1/community/chat/{match_id}/messages', 'GET')
handle_community_chat_match_id_stream_get = compat('/api/v1/community/chat/{match_id}/stream', 'GET')
handle_community_badges_get = compat('/api/v1/community/badges', 'GET')
handle_community_blocks_get = compat('/api/v1/community/blocks', 'GET')
handle_community_posts_get = compat('/api/v1/community/posts', 'GET')
handle_community_polls_get = compat('/api/v1/community/polls', 'GET')
handle_community_polls_poll_id_get = compat('/api/v1/community/polls/{poll_id}', 'GET')
handle_community_posts_post_id_comments_get = compat('/api/v1/community/posts/{post_id}/comments', 'GET')
handle_community_teams_team_id_get = compat('/api/v1/community/teams/{team_id}', 'GET')
handle_community_users_username_get = compat('/api/v1/community/users/{username}', 'GET')
handle_community_chat_messages_post = compat('/api/v1/community/chat/messages', 'POST')
handle_community_reports_post = compat('/api/v1/community/reports', 'POST')
handle_community_block_post = compat('/api/v1/community/block', 'POST')
handle_community_unblock_post = compat('/api/v1/community/unblock', 'POST')
handle_community_mute_post = compat('/api/v1/community/mute', 'POST')
handle_community_unmute_post = compat('/api/v1/community/unmute', 'POST')
handle_community_follow_post = compat('/api/v1/community/follow', 'POST')
handle_community_unfollow_post = compat('/api/v1/community/unfollow', 'POST')
handle_community_posts_post = compat('/api/v1/community/posts', 'POST')
handle_community_posts_post_id_comments_post = compat('/api/v1/community/posts/{post_id}/comments', 'POST')
handle_community_posts_post_id_react_post = compat('/api/v1/community/posts/{post_id}/react', 'POST')
handle_community_posts_post_id_like_post = compat('/api/v1/community/posts/{post_id}/like', 'POST')
handle_community_polls_post = compat('/api/v1/community/polls', 'POST')
handle_community_polls_poll_id_vote_post = compat('/api/v1/community/polls/{poll_id}/vote', 'POST')
