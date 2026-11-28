"""Route declarations for the auth domain."""
from __future__ import annotations

from services.api.http.router import ROUTER
from services.api.http.schemas import QF, BF
from services.api.auth import controller as c

_REGISTERED = False

def register(router=ROUTER):
    """Idempotently add this domain's routes to the versioned router."""
    global _REGISTERED
    if _REGISTERED:
        return
    _REGISTERED = True
    router.add('POST', '/api/v1/auth/register', 'auth', c.handle_auth_register_post, QF.empty, BF.register, summary='Register a fan account', auth=None)
    router.add('POST', '/api/v1/auth/login', 'auth', c.handle_auth_login_post, QF.empty, BF.login, summary='Fan login', auth=None)
    router.add('POST', '/api/v1/auth/logout', 'auth', c.handle_auth_logout_post, QF.empty, BF.empty, summary='Fan logout', auth='user')
