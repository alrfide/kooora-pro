#!/usr/bin/env python3
"""Create a PBKDF2-SHA256 admin password hash for .env (never stores password)."""
import getpass, hashlib, secrets
password=getpass.getpass('New admin password (16+ characters): ')
if len(password)<16: raise SystemExit('Use at least 16 characters.')
salt=secrets.token_bytes(16); iterations=310_000
digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,iterations).hex()
print(f'pbkdf2_sha256${iterations}${salt.hex()}${digest}')
