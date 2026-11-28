"""Versioned controllers for the system domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller
from services.api.http.router import ROUTER

handle_health_ping_get = compat('/api/v1/health/ping', 'GET')
handle_health_get = compat('/api/v1/health', 'GET')
handle_health_ready_get = compat('/api/v1/health/ready', 'GET')
openapi_document = openapi_controller(ROUTER)
swagger_ui = docs_controller(ROUTER)
handle_integration_status_get = compat('/api/v1/integration/status', 'GET')
handle_search_get = compat('/api/v1/search', 'GET')
handle_push_config_get = compat('/api/v1/push/config', 'GET')
handle_monetization_config_get = compat('/api/v1/monetization/config', 'GET')
handle_premium_status_get = compat('/api/v1/premium/status', 'GET')
handle_account_me_get = compat('/api/v1/account/me', 'GET')
handle_personalized_home_get = compat('/api/v1/personalized/home', 'GET')
handle_push_subscriptions_get = compat('/api/v1/push/subscriptions', 'GET')
handle_favorites_get = compat('/api/v1/favorites', 'GET')
handle_notifications_get = compat('/api/v1/notifications', 'GET')
handle_notification_preferences_get = compat('/api/v1/notification-preferences', 'GET')
handle_broadcast_guide_get = compat('/api/v1/broadcast/guide', 'GET')
handle_broadcast_match_get = compat('/api/v1/broadcast/match', 'GET')
handle_stream_get = compat('/api/v1/stream', 'GET')
handle_premium_checkout_post = compat('/api/v1/premium/checkout', 'POST')
handle_premium_cancel_post = compat('/api/v1/premium/cancel', 'POST')
handle_pay_test_token_confirm_post = compat('/api/v1/pay/test/{token}/confirm', 'POST')
handle_favorites_post = compat('/api/v1/favorites', 'POST')
handle_favorites_remove_post = compat('/api/v1/favorites/remove', 'POST')
handle_notifications_read_post = compat('/api/v1/notifications/read', 'POST')
handle_push_subscribe_post = compat('/api/v1/push/subscribe', 'POST')
handle_push_unsubscribe_post = compat('/api/v1/push/unsubscribe', 'POST')
handle_notification_preferences_post = compat('/api/v1/notification-preferences', 'POST')
