"""Route declarations for the system domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.system import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/health/ping', 'system', c.handle_health_ping_get, QF.empty, BF.empty, summary='Featherweight liveness probe', auth=None)
    router.add('GET', '/api/v1/health', 'system', c.handle_health_get, QF.empty, BF.empty, summary='Integration health summary', auth=None)
    router.add('GET', '/api/v1/health/ready', 'system', c.handle_health_ready_get, QF.empty, BF.empty, summary='Readiness including DB and sessions', auth=None)
    router.add('GET', '/api/v1/openapi.json', 'system', c.openapi_document, QF.empty, BF.empty, summary='OpenAPI 3.1 specification', auth=None)
    router.add('GET', '/api/v1/docs', 'system', c.swagger_ui, QF.empty, BF.empty, summary='Swagger UI', auth=None)
    router.add('GET', '/api/v1/integration/status', 'system', c.handle_integration_status_get, QF.empty, BF.empty, summary='Provider integration status', auth=None)
    router.add('GET', '/api/v1/search', 'system', c.handle_search_get, QF.text, BF.empty, summary='Cross-domain search', auth=None)
    router.add('GET', '/api/v1/push/config', 'system', c.handle_push_config_get, QF.empty, BF.empty, summary='Push configuration', auth=None)
    router.add('GET', '/api/v1/monetization/config', 'system', c.handle_monetization_config_get, QF.empty, BF.empty, summary='Monetization configuration', auth=None)
    router.add('GET', '/api/v1/premium/status', 'system', c.handle_premium_status_get, QF.empty, BF.empty, summary='Current fan premium entitlement', auth='user')
    router.add('GET', '/api/v1/account/me', 'system', c.handle_account_me_get, QF.empty, BF.empty, summary='Current fan account', auth='user')
    router.add('GET', '/api/v1/personalized/home', 'system', c.handle_personalized_home_get, QF.empty, BF.empty, summary='Personalized fixture list', auth='user')
    router.add('GET', '/api/v1/push/subscriptions', 'system', c.handle_push_subscriptions_get, QF.empty, BF.empty, summary='Fan push subscriptions', auth='user')
    router.add('GET', '/api/v1/favorites', 'system', c.handle_favorites_get, QF.empty, BF.empty, summary='Followed entities', auth='user')
    router.add('GET', '/api/v1/notifications', 'system', c.handle_notifications_get, QF.empty, BF.empty, summary='Fan notifications', auth='user')
    router.add('GET', '/api/v1/notification-preferences', 'system', c.handle_notification_preferences_get, QF.empty, BF.empty, summary='Notification preferences', auth='user')
    router.add('GET', '/api/v1/broadcast/guide', 'system', c.handle_broadcast_guide_get, QF.empty, BF.empty, summary='Broadcast guide', auth=None)
    router.add('GET', '/api/v1/broadcast/match', 'system', c.handle_broadcast_match_get, QF.match_ref, BF.empty, summary='Broadcast details for a match', auth=None)
    router.add('GET', '/api/v1/stream', 'system', c.handle_stream_get, QF.empty, BF.empty, summary='Server-sent event stream', auth=None)
    router.add('POST', '/api/v1/premium/checkout', 'system', c.handle_premium_checkout_post, QF.empty, BF.empty, summary='Start premium checkout', auth='user')
    router.add('POST', '/api/v1/premium/cancel', 'system', c.handle_premium_cancel_post, QF.empty, BF.empty, summary='Cancel premium subscription', auth='user')
    router.add('POST', '/api/v1/pay/test/{token}/confirm', 'system', c.handle_pay_test_token_confirm_post, QF.empty, BF.empty, summary='Test payment confirmation', auth=None)
    router.add('POST', '/api/v1/favorites', 'system', c.handle_favorites_post, QF.empty, BF.favorite, summary='Follow an entity', auth='user')
    router.add('POST', '/api/v1/favorites/remove', 'system', c.handle_favorites_remove_post, QF.empty, BF.favorite, summary='Unfollow an entity', auth='user')
    router.add('POST', '/api/v1/notifications/read', 'system', c.handle_notifications_read_post, QF.empty, BF.empty, summary='Mark notifications read', auth='user')
    router.add('POST', '/api/v1/push/subscribe', 'system', c.handle_push_subscribe_post, QF.empty, BF.push, summary='Subscribe to push', auth='user')
    router.add('POST', '/api/v1/push/unsubscribe', 'system', c.handle_push_unsubscribe_post, QF.empty, BF.push, summary='Unsubscribe from push', auth='user')
    router.add('POST', '/api/v1/notification-preferences', 'system', c.handle_notification_preferences_post, QF.empty, BF.preferences, summary='Update notification preferences', auth='user')
