"""Versioned controllers for the auth domain."""
from __future__ import annotations

from services.api.http.compat import compat, openapi_controller, docs_controller

handle_auth_register_post = compat('/api/v1/auth/register', 'POST')
handle_auth_login_post = compat('/api/v1/auth/login', 'POST')
handle_auth_logout_post = compat('/api/v1/auth/logout', 'POST')
