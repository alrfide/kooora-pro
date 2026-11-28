"""Route declarations for the community domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.community import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/community/chat/{match_id}/messages', 'community', c.handle_community_chat_match_id_messages_get, QF.chat, BF.empty, summary='Match chat messages', auth=None)
    router.add('GET', '/api/v1/community/chat/{match_id}/stream', 'community', c.handle_community_chat_match_id_stream_get, QF.empty, BF.empty, summary='Match chat stream', auth=None)
    router.add('GET', '/api/v1/community/badges', 'community', c.handle_community_badges_get, QF.empty, BF.empty, summary='Fan badges', auth='user')
    router.add('GET', '/api/v1/community/blocks', 'community', c.handle_community_blocks_get, QF.empty, BF.empty, summary='Blocked and muted fans', auth='user')
    router.add('GET', '/api/v1/community/posts', 'community', c.handle_community_posts_get, QF.community_posts, BF.empty, summary='Community feed', auth=None)
    router.add('GET', '/api/v1/community/polls', 'community', c.handle_community_polls_get, QF.empty, BF.empty, summary='Community polls', auth=None)
    router.add('GET', '/api/v1/community/polls/{poll_id}', 'community', c.handle_community_polls_poll_id_get, QF.empty, BF.empty, summary='Poll detail', auth=None)
    router.add('GET', '/api/v1/community/posts/{post_id}/comments', 'community', c.handle_community_posts_post_id_comments_get, QF.empty, BF.empty, summary='Post comments', auth=None)
    router.add('GET', '/api/v1/community/teams/{team_id}', 'community', c.handle_community_teams_team_id_get, QF.empty, BF.empty, summary='Team community', auth=None)
    router.add('GET', '/api/v1/community/users/{username}', 'community', c.handle_community_users_username_get, QF.empty, BF.empty, summary='Fan profile', auth=None)
    router.add('POST', '/api/v1/community/chat/messages', 'community', c.handle_community_chat_messages_post, QF.empty, BF.chat_message, summary='Send a chat message', auth='user')
    router.add('POST', '/api/v1/community/reports', 'community', c.handle_community_reports_post, QF.empty, BF.report, summary='Report content', auth='user')
    router.add('POST', '/api/v1/community/block', 'community', c.handle_community_block_post, QF.empty, BF.target_user, summary='Block a fan', auth='user')
    router.add('POST', '/api/v1/community/unblock', 'community', c.handle_community_unblock_post, QF.empty, BF.target_user, summary='Unblock a fan', auth='user')
    router.add('POST', '/api/v1/community/mute', 'community', c.handle_community_mute_post, QF.empty, BF.target_user, summary='Mute a fan', auth='user')
    router.add('POST', '/api/v1/community/unmute', 'community', c.handle_community_unmute_post, QF.empty, BF.target_user, summary='Unmute a fan', auth='user')
    router.add('POST', '/api/v1/community/follow', 'community', c.handle_community_follow_post, QF.empty, BF.target_user, summary='Follow a fan', auth='user')
    router.add('POST', '/api/v1/community/unfollow', 'community', c.handle_community_unfollow_post, QF.empty, BF.target_user, summary='Unfollow a fan', auth='user')
    router.add('POST', '/api/v1/community/posts', 'community', c.handle_community_posts_post, QF.empty, BF.post, summary='Create a post', auth='user')
    router.add('POST', '/api/v1/community/posts/{post_id}/comments', 'community', c.handle_community_posts_post_id_comments_post, QF.empty, BF.comment, summary='Comment on a post', auth='user')
    router.add('POST', '/api/v1/community/posts/{post_id}/react', 'community', c.handle_community_posts_post_id_react_post, QF.empty, BF.reaction, summary='React to a post', auth='user')
    router.add('POST', '/api/v1/community/posts/{post_id}/like', 'community', c.handle_community_posts_post_id_like_post, QF.empty, BF.empty, summary='Like a post', auth='user')
    router.add('POST', '/api/v1/community/polls', 'community', c.handle_community_polls_post, QF.empty, BF.poll, summary='Create a poll', auth='user')
    router.add('POST', '/api/v1/community/polls/{poll_id}/vote', 'community', c.handle_community_polls_poll_id_vote_post, QF.empty, BF.vote, summary='Vote in a poll', auth='user')
