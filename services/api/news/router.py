"""Route declarations for the news domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.news import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('GET', '/api/v1/reports', 'news', c.handle_reports_get, QF.pagination, BF.empty, summary='Published editorial reports', auth=None)
    router.add('GET', '/api/v1/reports/{report_id}', 'news', c.handle_reports_report_id_get, QF.empty, BF.empty, summary='Published editorial report detail', auth=None)
    router.add('GET', '/api/v1/news', 'news', c.handle_news_get, QF.text, BF.empty, summary='News feed', auth=None)
    router.add('GET', '/api/v1/admin/reports', 'news', c.handle_admin_reports_get, QF.pagination, BF.empty, summary='Admin report list', auth='admin')
    router.add('GET', '/api/v1/admin/reports/{report_id}', 'news', c.handle_admin_reports_report_id_get, QF.empty, BF.empty, summary='Admin report detail', auth='admin')
