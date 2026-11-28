"""Versioned controllers for the news domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_reports_get = compat('/api/v1/reports', 'GET')
handle_reports_report_id_get = compat('/api/v1/reports/{report_id}', 'GET')
handle_news_get = compat('/api/v1/news', 'GET')
handle_admin_reports_get = compat('/api/v1/admin/reports', 'GET')
handle_admin_reports_report_id_get = compat('/api/v1/admin/reports/{report_id}', 'GET')
