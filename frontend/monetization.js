/* KOOORA PRO — Phase 9 monetization client (test machinery only).
 *
 * This file is served ONLY while the monetization test machinery is
 * enabled (MONETIZATION_MODE=test with ADS_ENABLED / PREMIUM_ENABLED).
 * With flags off the server answers 404 for /monetization.js and the
 * shell never references it: zero public trace.
 *
 * Duties:
 *  1. Ad-free Premium: ask the server for this fan's config; when the
 *     fan is Premium, remove every injected .ad-slot element.
 *  2. Premium panel: wire the fan-workspace panel injected by the
 *     server — status, test checkout redirect, cancellation.
 * No third-party ad or payment script is loaded here, ever, in this
 * phase.
 */
(function () {
  'use strict';
  var token = '';
  try {
    token = localStorage.getItem('kooora-fan-token') ||
            sessionStorage.getItem('kooora-fan-token') || '';
  } catch (e) { token = ''; }

  function authHeaders() {
    var h = { 'Content-Type': 'application/json' };
    if (token) h['Authorization'] = 'Bearer ' + token;
    return h;
  }

  function suppressAdsForPremium() {
    if (!token) return;
    fetch('/api/monetization/config', { headers: authHeaders() })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (cfg) {
        if (cfg && cfg.ads_suppressed) {
          document.querySelectorAll('.ad-slot').forEach(function (el) { el.remove(); });
        }
      })
      .catch(function () { /* ads stay; nothing breaks */ });
  }

  var panel = document.getElementById('premium-panel');
  function renderStatus(st) {
    if (!panel) return;
    var statusEl = document.getElementById('premium-status');
    var priceEl = document.getElementById('premium-price');
    var subBtn = document.getElementById('premium-subscribe');
    var cancelBtn = document.getElementById('premium-cancel');
    if (!statusEl) return;
    if (st && st.premium) {
      var until = st.premium_until ? new Date(st.premium_until * 1000).toLocaleDateString() : '';
      statusEl.textContent = 'اشتراك Premium التجريبي فعّال' + (until ? ' حتى ' + until : '') + ' — الإعلانات مخفية عنك وتفاصيل التقييمات وxG والتوقعات مفتوحة.';
      if (subBtn) subBtn.hidden = true;
      if (cancelBtn) cancelBtn.hidden = false;
    } else {
      statusEl.textContent = 'لا اشتراك فعّال — جرّب Premium في وضع الاختبار.';
      if (subBtn) subBtn.hidden = false;
      if (cancelBtn) cancelBtn.hidden = true;
    }
    if (priceEl && st && st.price) {
      priceEl.textContent = 'السعر المرجعي للاختبار: ' + st.price.amount + ' ' + st.price.currency + ' / شهر — دفع محاكى، لا مبالغ حقيقية.';
    }
  }

  function loadStatus() {
    if (!panel || !token) return;
    fetch('/api/premium/status', { headers: authHeaders() })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (st) { renderStatus(st); })
      .catch(function () { /* panel keeps its placeholder text */ });
  }

  function wirePanel() {
    if (!panel) return;
    var workspace = document.getElementById('fan-workspace');
    var sync = function () {
      panel.hidden = !workspace || workspace.hidden;
      if (!panel.hidden) { loadStatus(); suppressAdsForPremium(); }
    };
    if (workspace && window.MutationObserver) {
      new MutationObserver(sync).observe(workspace, { attributes: true, attributeFilter: ['hidden'] });
    }
    sync();
    var subBtn = document.getElementById('premium-subscribe');
    if (subBtn) subBtn.addEventListener('click', function () {
      fetch('/api/premium/checkout', { method: 'POST', headers: authHeaders(), body: '{}' })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          if (res.ok && res.d.checkout_url) { window.location = res.d.checkout_url; }
          else if (res.ok && res.d.already_active) { loadStatus(); }
          else { renderStatus(null); }
        })
        .catch(function () { /* stay on the panel */ });
    });
    var cancelBtn = document.getElementById('premium-cancel');
    if (cancelBtn) cancelBtn.addEventListener('click', function () {
      fetch('/api/premium/cancel', { method: 'POST', headers: authHeaders(), body: '{}' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function () { loadStatus(); })
        .catch(function () { /* stay on the panel */ });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { suppressAdsForPremium(); wirePanel(); });
  } else {
    suppressAdsForPremium();
    wirePanel();
  }
})();
