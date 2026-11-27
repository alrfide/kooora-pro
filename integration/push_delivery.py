"""Phase 6 (surpass plan): the Web Push delivery worker's sender.

Everything the client side already spoke — VAPID (RFC 8292), payload
encryption (RFC 8291 "aes128gcm"), subscriptions, the service worker —
was built in earlier iterations; what was missing is this: a sender.

Dependency-free by project discipline: P-256 ECDH/ECDSA, HKDF-SHA256
and AES-128-GCM are implemented here in pure Python (payloads are a
few hundred bytes, so speed is irrelevant) and proven against the
worked example in RFC 8291 Section 5 / Appendix A by the test suite —
byte for byte, not by assertion.

Delivery semantics: 201 = delivered; 404/410 = the subscription is
gone (caller deletes it); 429/5xx = retryable; anything else =
rejected (configuration problem — do not hammer). Only notifications
younger than MAX_NOTIFICATION_AGE are pushed: older rows are history,
not alerts.
"""
from __future__ import annotations

import base64, hashlib, hmac, json, secrets, time, urllib.error, urllib.request
from typing import Any, Callable

# ---------------------------------------------------------------- P-256
_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_A = _P - 3
_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5
_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (_GX, _GY)

MAX_NOTIFICATION_AGE = 24 * 3600


def _inv(x: int, m: int) -> int:
    return pow(x % m, m - 2, m)


def point_add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1 = p1
    x2, y2 = p2
    if x1 == x2 and (y1 + y2) % _P == 0:
        return None
    if p1 == p2:
        slope = (3 * x1 * x1 + _A) * _inv(2 * y1, _P) % _P
    else:
        slope = (y2 - y1) * _inv(x2 - x1, _P) % _P
    x3 = (slope * slope - x1 - x2) % _P
    return x3, (slope * (x1 - x3) - y1) % _P


def point_mul(k: int, point=G):
    result = None
    addend = point
    while k:
        if k & 1:
            result = point_add(result, addend)
        addend = point_add(addend, addend)
        k >>= 1
    return result


def point_bytes(point) -> bytes:
    return b'\x04' + point[0].to_bytes(32, 'big') + point[1].to_bytes(32, 'big')


def parse_point(data: bytes):
    if len(data) != 65 or data[0] != 0x04:
        raise ValueError('expected a 65-byte uncompressed P-256 point')
    x = int.from_bytes(data[1:33], 'big')
    y = int.from_bytes(data[33:65], 'big')
    if not (0 <= x < _P and 0 <= y < _P):
        raise ValueError('point coordinates out of range')
    if (y * y - (x * x * x + _A * x + _B)) % _P != 0:
        raise ValueError('point is not on the P-256 curve')
    return x, y


def ecdsa_sign(private_scalar: int, message: bytes) -> bytes:
    z = int.from_bytes(hashlib.sha256(message).digest(), 'big')
    while True:
        k = secrets.randbelow(_N - 1) + 1
        r = point_mul(k)[0] % _N
        if not r:
            continue
        s = _inv(k, _N) * (z + r * private_scalar) % _N
        if s:
            return r.to_bytes(32, 'big') + s.to_bytes(32, 'big')


def ecdsa_verify(public_point, signature: bytes, message: bytes) -> bool:
    if len(signature) != 64:
        return False
    r = int.from_bytes(signature[:32], 'big')
    s = int.from_bytes(signature[32:], 'big')
    if not (1 <= r < _N and 1 <= s < _N):
        return False
    z = int.from_bytes(hashlib.sha256(message).digest(), 'big')
    w = _inv(s, _N)
    point = point_add(point_mul(z * w % _N), point_mul(r * w % _N, public_point))
    return point is not None and point[0] % _N == r


# ---------------------------------------------------------------- AES-128-GCM
def _gf_mul8(a: int, b: int) -> int:
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF
        b >>= 1
    return result


def _build_sbox() -> list[int]:
    sbox = []
    for x in range(256):
        inv = 0 if x == 0 else _gf_pow(x, 254)
        s = inv ^ _rotl8(inv, 1) ^ _rotl8(inv, 2) ^ _rotl8(inv, 3) ^ _rotl8(inv, 4) ^ 0x63
        sbox.append(s & 0xFF)
    return sbox


def _gf_pow(a: int, e: int) -> int:
    result = 1
    while e:
        if e & 1:
            result = _gf_mul8(result, a)
        a = _gf_mul8(a, a)
        e >>= 1
    return result


def _rotl8(x: int, n: int) -> int:
    return ((x << n) | (x >> (8 - n))) & 0xFF


_SBOX = _build_sbox()
_RCON = [1]
for _i in range(9):
    _RCON.append(_gf_mul8(_RCON[-1], 2))


def _aes_expand_key(key: bytes) -> list[list[int]]:
    words = [list(key[i:i + 4]) for i in range(0, 16, 4)]
    for i in range(4, 44):
        temp = list(words[i - 1])
        if i % 4 == 0:
            temp = [_SBOX[temp[1]] ^ _RCON[i // 4 - 1], _SBOX[temp[2]],
                    _SBOX[temp[3]], _SBOX[temp[0]]]
        words.append([words[i - 4][j] ^ temp[j] for j in range(4)])
    return words


def _aes_encrypt_block(key: bytes, block: bytes) -> bytes:
    words = _aes_expand_key(key)
    state = [[block[r + 4 * c] for c in range(4)] for r in range(4)]

    def add_round(rnd):
        for c in range(4):
            for r in range(4):
                state[r][c] ^= words[4 * rnd + c][r]

    def sub_bytes():
        for r in range(4):
            for c in range(4):
                state[r][c] = _SBOX[state[r][c]]

    def shift_rows():
        for r in range(1, 4):
            row = [state[r][c] for c in range(4)]
            for c in range(4):
                state[r][c] = row[(c + r) % 4]

    def mix_columns():
        for c in range(4):
            a = [state[r][c] for r in range(4)]
            state[0][c] = _gf_mul8(a[0], 2) ^ _gf_mul8(a[1], 3) ^ a[2] ^ a[3]
            state[1][c] = a[0] ^ _gf_mul8(a[1], 2) ^ _gf_mul8(a[2], 3) ^ a[3]
            state[2][c] = a[0] ^ a[1] ^ _gf_mul8(a[2], 2) ^ _gf_mul8(a[3], 3)
            state[3][c] = _gf_mul8(a[0], 3) ^ a[1] ^ a[2] ^ _gf_mul8(a[3], 2)

    add_round(0)
    for rnd in range(1, 10):
        sub_bytes(); shift_rows(); mix_columns(); add_round(rnd)
    sub_bytes(); shift_rows(); add_round(10)
    return bytes(state[r][c] for c in range(4) for r in range(4))


def _ghash(h: bytes, data: bytes) -> bytes:
    hint = int.from_bytes(h, 'big')
    y = 0
    for offset in range(0, len(data), 16):
        block = data[offset:offset + 16].ljust(16, b'\x00')
        y ^= int.from_bytes(block, 'big')
        # Multiply y by H in GF(2^128), polynomial x^128 + x^7 + x^2 + x + 1.
        z, v = 0, hint
        for i in range(128):
            if (y >> (127 - i)) & 1:
                z ^= v
            v = (v >> 1) ^ (0xE1000000000000000000000000000000 if v & 1 else 0)
        y = z
    return y.to_bytes(16, 'big')


def aes128_gcm_encrypt(key: bytes, nonce: bytes, plaintext: bytes,
                       aad: bytes = b'') -> bytes:
    """Returns ciphertext || 16-byte tag (AEAD_AES_128_GCM)."""
    h = _aes_encrypt_block(key, b'\x00' * 16)
    j0 = nonce + b'\x00\x00\x00\x01'
    ciphertext = bytearray()
    counter = 1
    for offset in range(0, len(plaintext), 16):
        counter += 1
        keystream = _aes_encrypt_block(key, nonce + counter.to_bytes(4, 'big'))
        block = plaintext[offset:offset + 16]
        ciphertext.extend(b ^ k for b, k in zip(block, keystream))
    lengths = (len(aad) * 8).to_bytes(8, 'big') + (len(ciphertext) * 8).to_bytes(8, 'big')
    padded = aad.ljust((len(aad) + 15) // 16 * 16, b'\x00') + bytes(ciphertext).ljust(
        (len(ciphertext) + 15) // 16 * 16, b'\x00') + lengths
    s = _ghash(h, padded)
    tag = bytes(a ^ b for a, b in zip(_aes_encrypt_block(key, j0), s))
    return bytes(ciphertext) + tag


# ---------------------------------------------------------------- RFC 8291
def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + '=' * (-len(value) % 4))


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def _hmac(key: bytes, data: bytes) -> bytes:
    return hmac.new(key, data, hashlib.sha256).digest()


def encrypt_payload(ua_public: bytes, auth_secret: bytes, plaintext: bytes, *,
                    as_private: int | None = None, salt: bytes | None = None,
                    padding: int = 0) -> bytes:
    """Encrypt one push message (RFC 8291, single record). The as_private
    and salt parameters exist so the RFC's worked example can be
    reproduced exactly in tests; production leaves them random."""
    ua_point = parse_point(ua_public)
    if as_private is None:
        as_private = secrets.randbelow(_N - 1) + 1
    as_point = point_mul(as_private)
    as_public = point_bytes(as_point)
    shared = point_mul(as_private, ua_point)[0].to_bytes(32, 'big')
    prk_key = _hmac(auth_secret, shared)
    key_info = b'WebPush: info\x00' + ua_public + as_public
    ikm = _hmac(prk_key, key_info + b'\x01')
    salt = salt or secrets.token_bytes(16)
    prk = _hmac(salt, ikm)
    cek = _hmac(prk, b'Content-Encoding: aes128gcm\x00\x01')[:16]
    nonce = _hmac(prk, b'Content-Encoding: nonce\x00\x01')[:12]
    record = plaintext + b'\x02' + b'\x00' * padding
    body = aes128_gcm_encrypt(cek, nonce, record)
    header = salt + (4096).to_bytes(4, 'big') + bytes([len(as_public)]) + as_public
    return header + body


# ---------------------------------------------------------------- VAPID (RFC 8292)
def generate_vapid_keypair() -> tuple[str, str]:
    private = secrets.randbelow(_N - 1) + 1
    return b64url_encode(point_bytes(point_mul(private))), \
        b64url_encode(private.to_bytes(32, 'big'))


def vapid_authorization(endpoint: str, subject: str, public_b64: str,
                        private_b64: str, *, now: int | None = None) -> str:
    from urllib.parse import urlsplit
    parts = urlsplit(endpoint)
    audience = f'{parts.scheme}://{parts.netloc}'
    now = int(time.time()) if now is None else now
    header = b64url_encode(json.dumps({'typ': 'JWT', 'alg': 'ES256'},
                                      separators=(',', ':')).encode())
    claims = b64url_encode(json.dumps({'aud': audience, 'exp': now + 12 * 3600,
                                       'sub': subject},
                                      separators=(',', ':')).encode())
    signing_input = f'{header}.{claims}'.encode()
    private = int.from_bytes(b64url_decode(private_b64), 'big')
    signature = ecdsa_sign(private, signing_input)
    return f'vapid t={header}.{claims}.{b64url_encode(signature)}, k={public_b64}'


def vapid_configured(env: dict | None = None) -> bool:
    import os
    env = os.environ if env is None else env
    return bool(env.get('VAPID_PUBLIC_KEY', '').strip()
                and env.get('VAPID_PRIVATE_KEY', '').strip())


# ---------------------------------------------------------------- sending
def send_push(subscription: dict, payload: dict, *, public_key: str,
              private_key: str, subject: str, ttl: int = 3600,
              timeout: int = 10) -> dict:
    """Send one encrypted push. Returns an outcome dict; never raises for
    network or service errors."""
    endpoint = str(subscription.get('endpoint') or '')
    keys = subscription.get('keys') or {}
    try:
        ua_public = b64url_decode(str(keys.get('p256dh') or ''))
        auth_secret = b64url_decode(str(keys.get('auth') or ''))
        body = encrypt_payload(ua_public, auth_secret,
                               json.dumps(payload, ensure_ascii=False).encode())
    except (ValueError, TypeError) as exc:
        return {'outcome': 'rejected', 'status': None, 'detail': f'invalid subscription keys: {exc}'}
    request = urllib.request.Request(endpoint, data=body, method='POST', headers={
        'Content-Type': 'application/octet-stream',
        'Content-Encoding': 'aes128gcm',
        'TTL': str(ttl),
        'Urgency': 'high',
        'Authorization': vapid_authorization(endpoint, subject, public_key, private_key),
    })
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        status = exc.code
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {'outcome': 'retryable', 'status': None, 'detail': str(exc)}
    if status in (200, 201, 202):
        return {'outcome': 'delivered', 'status': status, 'detail': ''}
    if status in (404, 410):
        return {'outcome': 'gone', 'status': status, 'detail': 'subscription expired or unregistered'}
    if status == 429 or status >= 500:
        return {'outcome': 'retryable', 'status': status, 'detail': f'push service returned {status}'}
    return {'outcome': 'rejected', 'status': status, 'detail': f'push service returned {status}'}


# ---------------------------------------------------------------- worker core
def deliver_pending(connect: Callable, ledger: dict, *, public_key: str,
                    private_key: str, subject: str, now: int | None = None,
                    limit: int = 200) -> tuple[dict, dict]:
    """Push every fresh, not-yet-delivered fan notification to its user's
    subscriptions. `ledger` is mutated and returned (the caller persists
    it). Returns (summary, ledger)."""
    now = int(time.time()) if now is None else now
    summary = {'delivered': 0, 'gone': 0, 'retryable': 0, 'rejected': 0, 'skipped': 0}
    sent = ledger.setdefault('sent', {})
    with connect() as c:
        rows = [dict(r) for r in c.execute(
            "SELECT id,user_id,category,title,body,match_id,event_id,created_at "
            "FROM notifications WHERE category IN ('goals','red_cards') "
            "AND created_at>=? ORDER BY created_at", (now - MAX_NOTIFICATION_AGE,))]
        subscriptions: dict[str, list[dict]] = {}
        for row in [dict(r) for r in c.execute(
                'SELECT user_id,endpoint,subscription_json FROM push_subscriptions')]:
            try:
                subscriptions.setdefault(row['user_id'], []).append(
                    json.loads(row['subscription_json']))
            except ValueError:
                continue
        gone_endpoints = []
        attempts = 0
        for note in rows:
            for sub in subscriptions.get(note['user_id'], []):
                if attempts >= limit:
                    break
                key = f"{note['id']}:{hashlib.sha256(str(sub.get('endpoint')).encode()).hexdigest()[:16]}"
                if key in sent:
                    summary['skipped'] += 1
                    continue
                attempts += 1
                result = send_push(sub, {
                    'title': note['title'], 'body': note['body'],
                    'tag': note['event_id'] or note['id'],
                    'event_id': note['event_id'], 'match_id': note['match_id'],
                    'url': '/',
                }, public_key=public_key, private_key=private_key, subject=subject)
                summary[result['outcome']] += 1
                if result['outcome'] in ('delivered', 'rejected'):
                    sent[key] = {'status': result['outcome'], 'http': result['status'],
                                 'at': now, 'detail': result['detail'][:200]}
                if result['outcome'] == 'gone':
                    gone_endpoints.append(str(sub.get('endpoint')))
                    sent[key] = {'status': 'gone', 'http': result['status'], 'at': now}
        for endpoint in gone_endpoints:
            c.execute('DELETE FROM push_subscriptions WHERE endpoint=?', (endpoint,))
    return summary, ledger
