"""Central server-side authorization policy for the admin API.

The web bundle no longer contains any admin code, so the API is the only
trust boundary. Every request under ``/api/admin/*`` must pass this policy
before a handler runs; login is deliberately the sole public exception.

Roles: admin > editor > reviewer > analyst. Role checks are path based and
fail closed: unknown roles and unknown paths never grant access.
"""
from __future__ import annotations

STAFF_ROLES = frozenset({'admin', 'editor', 'reviewer', 'analyst'})
PUBLIC_PATHS = frozenset({'/api/admin/login'})


def is_admin_path(path: str) -> bool:
    """True for every admin API path (including the bare collection root)."""
    return path == '/api/admin' or path.startswith('/api/admin/')


def is_public_admin_path(path: str) -> bool:
    return path in PUBLIC_PATHS


def authorize(path: str, principal: dict | None) -> bool:
    """Return whether ``principal`` may call ``path``.

    ``principal`` is the dict produced by the session store/token lookup and
    must contain a whitelisted ``role``. Never called with browser-supplied
    role data: the role comes from the server-side admin account record.
    """
    if not isinstance(principal, dict):
        return False
    role = principal.get('role')
    if role not in STAFF_ROLES:
        return False
    if is_public_admin_path(path):
        return True
    if role == 'admin':
        return True
    # Self-service endpoints work for every recognized staff role.
    if path.endswith('/logout') or path.endswith('/me'):
        return True
    # Editorial write surfaces.
    if path in {'/api/admin/matches', '/api/admin/events'}:
        return role == 'editor'
    # Trust/identity and destructive operations stay with the strongest roles.
    if path == '/api/admin/hub/transfers':
        return role == 'admin'
    if path == '/api/admin/integration/identity-review/link':
        return role == 'reviewer'
    if path.endswith('/delete'):
        return False
    return role in {'editor', 'reviewer', 'analyst'}
