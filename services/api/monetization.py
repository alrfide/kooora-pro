"""Phase 9: monetization readiness — built, tested, and OFF by default.

This module is the entire business-model machinery of KOOORA PRO, shipped
deliberately dark. Nothing in it is publicly visible, and no revenue
exists or is claimed, until a future documented commercial decision
(see docs/MONETIZATION.md) flips the flags:

* ``MONETIZATION_MODE`` — ``off`` (default) | ``test`` | ``live``.
  ``off``: the machinery does not exist publicly — no ad slots in the
  served shell, no premium upsell, checkout routes 404.
  ``test``: full machinery, but only against the simulated test payment
  provider and clearly labelled house ad placeholders.
  ``live``: reserved. Checkout is refused until a real payment provider
  is configured (``PAYMENT_PROVIDER`` naming a real provider other than
  ``test``) AND ``COMMERCIAL_DECISION=approved`` is recorded; this phase
  ships no real provider, so live checkout always refuses honestly.
* ``ADS_ENABLED`` / ``PREMIUM_ENABLED`` — per-surface switches, both
  default ``0``; either one also requires the mode to allow it.
* ``PREMIUM_PRICE_USD`` — reference price (FotMob Premium reference is
  about $1.99/month); configuration, never a hardcoded claim.

All flags are read from the environment at call time, matching the
gateway's existing request-time env reads (PUBLIC_DOMAIN, ANALYTICS).

Premium entitlements live on the fan account (``users.premium_until`` /
``users.premium_source``) with a ``subscriptions`` ledger and a
``payment_events`` trail written by the provider-callback path.
"""
from __future__ import annotations

import os
import secrets
import time
from html import escape as html_escape

MODES = ("off", "test", "live")
TEST_PROVIDER = "test"

# Test-provider card semantics (the industry convention, e.g. Stripe's
# public test cards): 4242… always succeeds, 4000…0002 always declines,
# anything else is an invalid test card. No real card can ever be
# charged: the test provider moves no money and talks to no network.
TEST_SUCCESS_CARD = "4242424242424242"
TEST_DECLINE_CARD = "4000000000000002"

PERIOD_DAYS = 30  # one monthly period per successful test payment


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def monetization_mode() -> str:
    mode = (os.getenv("MONETIZATION_MODE", "off") or "off").strip().lower()
    return mode if mode in MODES else "off"


def ads_enabled() -> bool:
    return _truthy(os.getenv("ADS_ENABLED")) and monetization_mode() in ("test", "live")


def premium_enabled() -> bool:
    return _truthy(os.getenv("PREMIUM_ENABLED")) and monetization_mode() in ("test", "live")


def commercial_decision() -> bool:
    return (os.getenv("COMMERCIAL_DECISION", "") or "").strip().lower() == "approved"


def configured_provider() -> str:
    """The payment provider the deployment names, '' when none does."""
    return (os.getenv("PAYMENT_PROVIDER", "") or "").strip().lower()


def price_config() -> dict:
    try:
        amount = float(os.getenv("PREMIUM_PRICE_USD", "1.99"))
        if amount <= 0:
            amount = 1.99
    except (TypeError, ValueError):
        amount = 1.99
    return {"amount": amount, "currency": "USD", "period": "month",
            "period_days": PERIOD_DAYS,
            "reference": "Reference price only (FotMob Premium reference ~$1.99/month); no charge is possible in this phase."}


def checkout_block_reason() -> str | None:
    """Why premium checkout must refuse right now, or None when the test
    provider may run. Live mode never passes in this phase: there is no
    real provider integration, and pretending otherwise would be a lie."""
    mode = monetization_mode()
    if not premium_enabled():
        return "premium_not_enabled"
    if mode == "test":
        return None
    if mode == "live":
        if not commercial_decision():
            return "commercial_decision_not_recorded"
        provider = configured_provider()
        if not provider or provider == TEST_PROVIDER:
            return "live_payment_provider_not_configured"
        return "live_payment_provider_not_integrated"
    return "premium_not_enabled"


def public_config(principal: dict | None = None, entitlement: dict | None = None) -> dict:
    """What the client may know. With everything off this is an explicit
    all-off statement — no prices, no upsell copy, no provider names."""
    mode = monetization_mode()
    cfg = {
        "mode": mode,
        "ads_enabled": ads_enabled(),
        "premium_enabled": premium_enabled(),
        "commercial_decision": commercial_decision(),
    }
    if premium_enabled():
        cfg["premium"] = {"price": price_config(), "provider": TEST_PROVIDER if mode == "test" else None}
    if principal is not None and entitlement is not None:
        cfg["premium_active"] = bool(entitlement["premium"])
        cfg["ads_suppressed"] = bool(entitlement["premium"]) and ads_enabled()
    return cfg


# ---------------------------------------------------------------------------
# Test payment provider
# ---------------------------------------------------------------------------

def classify_test_card(number: str | None) -> str:
    """'success' | 'declined' | 'invalid' for a test-mode card number."""
    digits = "".join(ch for ch in str(number or "") if ch.isdigit())
    if digits == TEST_SUCCESS_CARD:
        return "success"
    if digits == TEST_DECLINE_CARD:
        return "declined"
    return "invalid"


class TestPaymentProvider:
    """Simulated hosted-checkout provider. Deterministic, offline, and
    incapable of touching a real payment network by construction."""

    name = TEST_PROVIDER

    def checkout_path(self, token: str) -> str:
        return f"/pay/test/{token}"


# ---------------------------------------------------------------------------
# Entitlements & the subscription ledger (connection = gateway connect())
# ---------------------------------------------------------------------------

def entitlement(c, user_id: str, now: int | None = None) -> dict:
    now = int(time.time()) if now is None else now
    row = c.execute(
        "SELECT premium_until, premium_source FROM users WHERE id=?",
        (user_id,)).fetchone()
    premium_until = row["premium_until"] if row else None
    source = row["premium_source"] if row else None
    # The "current" subscription is the active one when one exists —
    # created_at has one-second resolution, so a declined attempt and
    # its successful retry inside the same second must not let the
    # failure shadow the active subscription.
    sub = c.execute(
        "SELECT id, provider, status, amount, currency, period_start,"
        " period_end, cancelled_at, created_at, updated_at FROM"
        " subscriptions WHERE user_id=? ORDER BY CASE status"
        " WHEN 'active' THEN 0 WHEN 'pending' THEN 1"
        " WHEN 'cancelled' THEN 2 ELSE 3 END, created_at DESC LIMIT 1",
        (user_id,)).fetchone()
    return {
        "premium": bool(premium_until and premium_until > now),
        "premium_until": premium_until,
        "source": source,
        "subscription": dict(sub) if sub else None,
    }


def is_premium(c, user_id: str, now: int | None = None) -> bool:
    return entitlement(c, user_id, now)["premium"]


def start_checkout(c, user_id: str, now: int | None = None) -> dict:
    """Create (or reuse) a pending test subscription and its hosted
    checkout token. One live checkout per fan: an already-active
    subscription is reported, not duplicated."""
    now = int(time.time()) if now is None else now
    current = entitlement(c, user_id, now)
    if current["premium"]:
        return {"already_active": True, "subscription": current["subscription"]}
    pending = c.execute(
        "SELECT id, checkout_token, amount, currency FROM subscriptions"
        " WHERE user_id=? AND status='pending' ORDER BY created_at DESC"
        " LIMIT 1", (user_id,)).fetchone()
    price = price_config()
    if pending:
        sub_id, token = pending["id"], pending["checkout_token"]
        amount, currency = pending["amount"], pending["currency"]
    else:
        sub_id = "sub_" + secrets.token_urlsafe(12)
        token = secrets.token_urlsafe(24)
        amount, currency = price["amount"], price["currency"]
        c.execute(
            "INSERT INTO subscriptions(id, user_id, provider, status,"
            " amount, currency, checkout_token, created_at, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)",
            (sub_id, user_id, TEST_PROVIDER, "pending", amount, currency,
             token, now, now))
    return {
        "already_active": False,
        "subscription_id": sub_id,
        "checkout_token": token,
        "checkout_url": TestPaymentProvider().checkout_path(token),
        "amount": amount, "currency": currency, "provider": TEST_PROVIDER,
    }


def find_checkout(c, token: str):
    if not token:
        return None
    return c.execute(
        "SELECT s.id, s.user_id, s.provider, s.status, s.amount,"
        " s.currency, s.checkout_token, u.username FROM subscriptions s"
        " JOIN users u ON u.id = s.user_id WHERE s.checkout_token=?",
        (token,)).fetchone()


def apply_provider_event(c, subscription_id: str, event_type: str,
                         detail: str = "", now: int | None = None) -> dict:
    """The provider-callback path: the ONLY way an entitlement changes
    in response to a payment. The test provider's confirm handler calls
    this exactly as a real provider's webhook would be handled."""
    now = int(time.time()) if now is None else now
    sub = c.execute(
        "SELECT id, user_id, provider, status FROM subscriptions"
        " WHERE id=?", (subscription_id,)).fetchone()
    if not sub:
        raise ValueError("subscription not found")
    c.execute(
        "INSERT INTO payment_events(subscription_id, provider, event_type,"
        " detail, created_at) VALUES(?,?,?,?,?)",
        (subscription_id, sub["provider"], event_type, detail[:500], now))
    if event_type == "payment_succeeded":
        period_end = now + PERIOD_DAYS * 86400
        c.execute(
            "UPDATE subscriptions SET status='active', period_start=?,"
            " period_end=?, updated_at=? WHERE id=?",
            (now, period_end, now, subscription_id))
        c.execute(
            "UPDATE users SET premium_until=?, premium_source=? WHERE id=?",
            (period_end, sub["provider"], sub["user_id"]))
    elif event_type == "payment_failed":
        c.execute(
            "UPDATE subscriptions SET status='payment_failed',"
            " updated_at=? WHERE id=?", (now, subscription_id))
    else:
        raise ValueError(f"unknown provider event: {event_type}")
    return entitlement(c, sub["user_id"], now)


def cancel_subscription(c, user_id: str, now: int | None = None,
                        immediate: bool = False) -> dict:
    """Cancel the fan's active subscription. Production semantics end
    the entitlement at period end; test mode ends it immediately so the
    full lifecycle is observable in one sitting (docs/MONETIZATION.md)."""
    now = int(time.time()) if now is None else now
    sub = c.execute(
        "SELECT id, period_end FROM subscriptions WHERE user_id=?"
        " AND status='active' ORDER BY created_at DESC LIMIT 1",
        (user_id,)).fetchone()
    if not sub:
        return entitlement(c, user_id, now)
    c.execute(
        "UPDATE subscriptions SET status='cancelled', cancelled_at=?,"
        " updated_at=? WHERE id=?", (now, now, sub["id"]))
    c.execute(
        "INSERT INTO payment_events(subscription_id, provider, event_type,"
        " detail, created_at) VALUES(?,?,?,?,?)",
        (sub["id"], TEST_PROVIDER, "subscription_cancelled",
         "immediate (test mode)" if immediate else "at period end", now))
    if immediate:
        c.execute("UPDATE users SET premium_until=? WHERE id=?",
                  (now, user_id))
    return entitlement(c, user_id, now)


# ---------------------------------------------------------------------------
# Simulated hosted checkout page (test mode only)
# ---------------------------------------------------------------------------

def render_test_checkout(sub) -> str:
    """The test provider's hosted page. It is labelled as a simulation
    in Arabic and English, shows the public test-card conventions, and
    posts JSON back to the confirm endpoint — it cannot touch a real
    payment network."""
    amount = f"{sub['amount']:.2f}"
    token = html_escape(str(sub["checkout_token"]), quote=True)
    username = html_escape(str(sub["username"]))
    return f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>بوابة دفع تجريبية — KOOORA PRO Premium</title>
<style>body{{background:#050d18;color:#e8f1f8;font-family:system-ui,sans-serif;margin:0;padding:24px}}
.card{{max-width:440px;margin:24px auto;background:#0a1a2c;border:1px solid #1d3a52;border-radius:14px;padding:22px}}
h1{{font-size:19px;margin:0 0 6px}} .muted{{color:#8fb0c9;font-size:13px;line-height:1.7}}
label{{display:block;margin:12px 0 4px;font-size:13px}} input{{width:100%;box-sizing:border-box;padding:10px;border-radius:8px;border:1px solid #1d3a52;background:#050d18;color:#e8f1f8}}
button{{width:100%;margin-top:16px;padding:12px;border:0;border-radius:9px;background:#0e7a4f;color:#fff;font-size:15px;cursor:pointer}}
.warn{{background:#3a2a05;border:1px solid #8a6d1d;color:#ffd97a;border-radius:9px;padding:10px;font-size:13px;line-height:1.7}}
#result{{margin-top:14px;font-size:14px;line-height:1.8}} a{{color:#57c8ff}}</style></head>
<body><div class="card">
<h1>KOOORA PRO Premium — دفع تجريبي</h1>
<p class="muted">المشترك: {username} · المبلغ: {amount} {html_escape(str(sub['currency']))} / شهر (سعر مرجعي للاختبار)</p>
<p class="warn">⚠️ بيئة اختبار — هذه ليست بوابة دفع حقيقية ولا تُخصم أي مبالغ.
بطاقة النجاح: <bdi>4242 4242 4242 4242</bdi> · بطاقة الرفض: <bdi>4000 0000 0000 0002</bdi> ·
أي تاريخ مستقبلي وأي رمز CVC صالحان للاختبار.</p>
<form id="pay-form">
<label>رقم البطاقة <input id="card-number" inputmode="numeric" autocomplete="off" required></label>
<label>تاريخ الانتهاء <input id="card-expiry" placeholder="12/30" autocomplete="off" required></label>
<label>CVC <input id="card-cvc" inputmode="numeric" autocomplete="off" required></label>
<button type="submit">ادفع (محاكاة)</button>
</form>
<div id="result" role="status"></div>
</div>
<script>
document.getElementById('pay-form').addEventListener('submit', async (e) => {{
  e.preventDefault();
  const out = document.getElementById('result');
  out.textContent = 'جارٍ تنفيذ الدفع التجريبي…';
  try {{
    const resp = await fetch('/pay/test/{token}/confirm', {{method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{card_number: document.getElementById('card-number').value,
        expiry: document.getElementById('card-expiry').value,
        cvc: document.getElementById('card-cvc').value}})}});
    const data = await resp.json();
    if (data.paid) {{
      out.innerHTML = '✅ تم الدفع التجريبي وفعِّل اشتراك Premium. <a href="/#fan">عودة إلى حسابك</a>';
    }} else {{
      out.textContent = '❌ ' + (data.error || 'فشل الدفع التجريبي');
    }}
  }} catch (err) {{ out.textContent = '❌ خطأ في الاتصال ببوابة الاختبار'; }}
}});
</script></body></html>"""


# ---------------------------------------------------------------------------
# Premium gating of real features (applied ONLY when premium is enabled)
# ---------------------------------------------------------------------------

def gate_ratings(rows: list[dict], premium: bool) -> tuple[list[dict], list[str]]:
    """Ratings summary stays public; the per-component breakdown
    (Phase 3) is the premium detail."""
    if premium:
        return rows, []
    gated = []
    for row in rows:
        copy = {k: v for k, v in row.items() if k != "breakdown"}
        copy["breakdown_locked"] = True
        gated.append(copy)
    return gated, ["ratings_breakdown"]


def gate_analytics(result: dict, premium: bool) -> tuple[dict, list[str]]:
    """Match comparison/timeline stay public; the estimated-xG detail
    block (Phase 4) is the premium detail."""
    if premium or not isinstance(result, dict) or "xg" not in result:
        return result, []
    gated = dict(result)
    gated["xg"] = {"locked": True,
                   "label": "Estimated xG detail is a Premium feature."}
    return gated, ["xg_detail"]


def gate_prediction(item: dict, premium: bool) -> tuple[dict, list[str]]:
    """1X2 headline probabilities stay public; expected goals and the
    extended markets (overs/BTTS) are the premium detail."""
    if premium or not isinstance(item, dict):
        return item, []
    gated = dict(item)
    probs = dict(item.get("probabilities") or {})
    locked = []
    for key in ("over_1_5_goals", "over_2_5_goals", "over_3_5_goals",
                "both_teams_to_score"):
        if key in probs:
            del probs[key]
            locked.append("prediction_" + key)
    if "expected_goals" in gated:
        del gated["expected_goals"]
        locked.append("prediction_expected_goals")
    gated["probabilities"] = probs
    return gated, locked
