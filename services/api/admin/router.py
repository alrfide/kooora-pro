"""Route declarations for the admin domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.admin import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/admin/monitoring', 'admin', c.handle_admin_monitoring_get, QF.empty, BF.empty, summary='Operations monitoring snapshot', auth='admin')
    router.add('GET', '/api/v1/admin/me', 'admin', c.handle_admin_me_get, QF.empty, BF.empty, summary='Current staff identity', auth='admin')
    router.add('GET', '/api/v1/admin/summary', 'admin', c.handle_admin_summary_get, QF.empty, BF.empty, summary='Admin dashboard summary', auth='admin')
    router.add('GET', '/api/v1/admin/audit', 'admin', c.handle_admin_audit_get, QF.pagination, BF.empty, summary='Audit log', auth='admin')
    router.add('GET', '/api/v1/admin/community/reports', 'admin', c.handle_admin_community_reports_get, QF.pagination, BF.empty, summary='Moderation queue', auth='admin')
    router.add('GET', '/api/v1/admin/monetization/subscriptions', 'admin', c.handle_admin_monetization_subscriptions_get, QF.pagination, BF.empty, summary='Subscriptions', auth='admin')
    router.add('GET', '/api/v1/admin/integration/summary', 'admin', c.handle_admin_integration_summary_get, QF.empty, BF.empty, summary='Integration summary', auth='admin')
    router.add('GET', '/api/v1/admin/integration/sync-runs', 'admin', c.handle_admin_integration_sync_runs_get, QF.pagination, BF.empty, summary='Sync runs', auth='admin')
    router.add('GET', '/api/v1/admin/integration/match-details', 'admin', c.handle_admin_integration_match_details_get, QF.match_ref, BF.empty, summary='Provider match details', auth='admin')
    router.add('GET', '/api/v1/admin/integration/identity-review', 'admin', c.handle_admin_integration_identity_review_get, QF.identity, BF.empty, summary='Identity review queue', auth='admin')
    router.add('GET', '/api/v1/admin/integration/entities', 'admin', c.handle_admin_integration_entities_get, QF.pagination, BF.empty, summary='Canonical entities', auth='admin')
    router.add('GET', '/api/v1/admin/integration/identity-suggestions', 'admin', c.handle_admin_integration_identity_suggestions_get, QF.identity, BF.empty, summary='Identity suggestions', auth='admin')
    router.add('POST', '/api/v1/admin/login', 'admin', c.handle_admin_login_post, QF.empty, BF.admin_login, summary='Staff login', auth=None)
    router.add('POST', '/api/v1/admin/logout', 'admin', c.handle_admin_logout_post, QF.empty, BF.empty, summary='Staff logout', auth='admin')
    router.add('POST', '/api/v1/admin/community/moderate', 'admin', c.handle_admin_community_moderate_post, QF.empty, BF.moderate, summary='Moderate reported content', auth='admin')
    router.add('POST', '/api/v1/admin/hub/transfers', 'admin', c.handle_admin_hub_transfers_post, QF.empty, BF.transfer_write, summary='Create a transfer record', auth='admin')
    router.add('POST', '/api/v1/admin/reports/generate', 'admin', c.handle_admin_reports_generate_post, QF.empty, BF.report_write, summary='Generate an editorial report', auth='admin')
    router.add('POST', '/api/v1/admin/matches', 'admin', c.handle_admin_matches_post, QF.empty, BF.match_write, summary='Create or update a match', auth='admin')
    router.add('POST', '/api/v1/admin/matches/delete', 'admin', c.handle_admin_matches_delete_post, QF.empty, BF.id_body, summary='Delete a match', auth='admin')
    router.add('POST', '/api/v1/admin/integration/identity-review/link', 'admin', c.handle_admin_integration_identity_review_link_post, QF.empty, BF.identity_link, summary='Link an external identity', auth='admin')
    router.add('POST', '/api/v1/admin/events', 'admin', c.handle_admin_events_post, QF.empty, BF.event_write, summary='Create a match event', auth='admin')
    router.add('POST', '/api/v1/admin/events/delete', 'admin', c.handle_admin_events_delete_post, QF.empty, BF.id_body, summary='Delete a match event', auth='admin')
    router.add('POST', '/api/v1/admin/broadcast/entry', 'admin', c.handle_admin_broadcast_entry_post, QF.empty, BF.broadcast_write, summary='Add a broadcast entry', auth='admin')
    router.add('POST', '/api/v1/admin/broadcast/entry/delete', 'admin', c.handle_admin_broadcast_entry_delete_post, QF.empty, BF.id_body, summary='Delete a broadcast entry', auth='admin')
    router.add('POST', '/api/v1/admin/broadcast/override', 'admin', c.handle_admin_broadcast_override_post, QF.empty, BF.broadcast_write, summary='Override a broadcast entry', auth='admin')
    router.add('POST', '/api/v1/admin/broadcast/override/delete', 'admin', c.handle_admin_broadcast_override_delete_post, QF.empty, BF.id_body, summary='Delete a broadcast override', auth='admin')
    router.add('POST', '/api/v1/admin/push/test', 'admin', c.handle_admin_push_test_post, QF.empty, BF.push_test, summary='Send a test push', auth='admin')
