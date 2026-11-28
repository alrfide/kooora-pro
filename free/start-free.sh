#!/bin/sh
# ============================================================
# KOOORA PRO — مشغّل الإطلاق المجاني (حاوية واحدة / نسخة واحدة)
# ============================================================
# يُستخدم كنقطة دخول لصورة free/Dockerfile.free على المنصات المجانية
# (Northflank Sandbox أساساً، وRender Free احتياطياً). يقوم بـ:
#   (أ) مزامنة ESPN أولى عند بدء فارغ — قبل تشغيل الخادم، حتى لا
#       تُزرع مباريات Demo في مخزن فارغ (init_db يزرعها عند الفراغ).
#   (ب) تشغيل عامل توصيل Web Push في الخلفية إن وُجدت مفاتيح VAPID.
#   (ج) حلقة صيانة داخل العملية (Phase 2 — ميزانية ESPN مخفّضة):
#       أول مرور في الخلفية: إثراء اللاعبين + OpenLigaDB + استيراد
#       football.json التاريخي (CC0) — لا يعطّل إقلاع الخادم أبداً.
#       ثم كل 30 دقيقة: نافذة ESPN القريبة فقط (اليوم وغداً)،
#       وكل 6 ساعات: النافذة الكاملة + OpenLigaDB،
#       وكل 7 أيام: دفعة TheSportsDB الوصفية.
#       الميزانية: ≈3,080 طلب ESPN/يوم بدل ≈23,232 (التفاصيل في
#       docs/PROVIDERS.md). كل المزامنات Idempotent — لا تكرار.
#   (د) تشغيل خادم الـAPI في المقدمة على $PORT (تحقنه المنصة).
# فشل أي مزامنة لا يمنع إقلاع الخادم أبداً: يخدم ما لديه (بيانات
# مخزّنة أو Demo موسومة بوضوح) وتعيد الحلقة المحاولة في إيقاعها.
# ============================================================
set -u

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"

# قيم افتراضية لمسار النسخة الواحدة المجانية (تُحترم إن ضبطتها المنصة)
export DATA_PROVIDER="${DATA_PROVIDER:-espn}"
export APP_TOPOLOGY="${APP_TOPOLOGY:-single}"
export KOOORA_PRIMARY_BACKEND="${KOOORA_PRIMARY_BACKEND:-sqlite}"
export MONETIZATION_MODE="${MONETIZATION_MODE:-off}"
export PORT="${PORT:-8080}"
DATABASE_PATH="${DATABASE_PATH:-$ROOT/database/kooora.db}"
CANONICAL_DATABASE_PATH="${CANONICAL_DATABASE_PATH:-$ROOT/database/canonical.db}"
export DATABASE_PATH CANONICAL_DATABASE_PATH

mkdir -p "$(dirname -- "$DATABASE_PATH")" "$(dirname -- "$CANONICAL_DATABASE_PATH")"

log() { echo "[free-launch] $*"; }

# --- (أ) هل المخزن فارغ؟ (لا مباريات غير Demo) -------------------
NON_DEMO=$(DATABASE_PATH_PROBE="$DATABASE_PATH" python3 -c '
import os, sqlite3
try:
    c = sqlite3.connect(os.environ["DATABASE_PATH_PROBE"])
    n = c.execute("SELECT COUNT(*) FROM matches WHERE source <> ?", ("demo",)).fetchone()[0]
except Exception:
    n = 0
print(n)' 2>/dev/null || echo 0)
case "$NON_DEMO" in ''|*[!0-9]*) NON_DEMO=0 ;; esac

if [ "$NON_DEMO" -eq 0 ]; then
  log "مخزن فارغ — بدء المزامنة الأولى من ESPN (كل البطولات المفعّلة)…"
  if python3 scripts/sync_espn.py; then
    log "اكتملت المزامنة الأولى."
  else
    log "تحذير: فشلت المزامنة الأولى — سيخدم الخادم بيانات Demo الموسومة وستعيد الحلقة المحاولة."
  fi
else
  log "مخزن موجود ($NON_DEMO مباراة حقيقية) — تخطّي المزامنة الأولى."
fi

# --- (ج) حلقة الصيانة: مرور أول في الخلفية، ثم إيقاعات متدرجة ----
(
  # First pass (background — never blocks the server). Ordering and
  # pacing are load-bearing on the free instance (gap fix, Phases 2+3
  # verification): the original order ran the player-data ESPN summary
  # fan-out first and the history import last, and the combined CPU
  # saturation starved the server's HTTP health check (>5 s) until
  # Render restarted the instance — wiping the ephemeral store, so
  # the cycle repeated and the history NEVER landed. Now: give the
  # server a head start, import the CC0 historical backbone FIRST
  # (one indexed upsert, the lightest big win), then the German
  # cross-check, and only then the summary fan-out — all niced below
  # the server's priority.
  sleep 20
  nice -n 10 python3 scripts/sync_football_json.py >/dev/null 2>&1 || true
  nice -n 10 python3 scripts/sync_openligadb.py >/dev/null 2>&1 || true
  nice -n 10 python3 scripts/sync_player_data.py >/dev/null 2>&1 || true
  TICK=0
  while true; do
    sleep 1800
    TICK=$((TICK+1))
    # Every 30 min: RECENT ESPN window only (today..tomorrow =
    # 2 days x 22 leagues = 44 calls) + player enrichment. The full
    # 11-day window is no longer re-fetched on this cadence.
    nice -n 10 python3 scripts/sync_espn.py --days-back 0 --days-forward 1 >/dev/null 2>&1 || true
    nice -n 10 python3 scripts/sync_player_data.py >/dev/null 2>&1 || true
    # Every 6 h (12 ticks): full ESPN window (242 calls) + OpenLigaDB.
    if [ $((TICK % 12)) -eq 0 ]; then
      nice -n 10 python3 scripts/sync_espn.py >/dev/null 2>&1 || true
      nice -n 10 python3 scripts/sync_openligadb.py >/dev/null 2>&1 || true
    fi
    # Every 7 days (336 ticks): TheSportsDB club metadata batch.
    if [ $((TICK % 336)) -eq 0 ]; then
      nice -n 10 python3 scripts/sync_thesportsdb.py >/dev/null 2>&1 || true
    fi
  done
) &
log "حلقة الصيانة تعمل (نافذة قريبة كل 30 دقيقة، كاملة كل 6 ساعات، وصفية كل 7 أيام)."

# --- (ج٢) تمريرة TheSportsDB الأولى في مسار مستقل -------------------
# Decoupled from the sequential first pass (2026-11-28 live evidence):
# chained after football.json + OpenLigaDB it never started in ~10 h
# on the throttled free instance (canonical entities 88 -> 90), so
# clubs whose only squad source is TheSportsDB rosters (e.g. Arsenal)
# stayed empty. It writes to the canonical store (plus a conditional
# logo UPDATE on the primary store), so running it in parallel is
# safe; the weekly tick in the maintenance loop stays as the refresh.
(
  sleep 25
  nice -n 10 python3 scripts/sync_thesportsdb.py >/dev/null 2>&1 || true
) &
log "تمريرة TheSportsDB الأولى تعمل في مسار مستقل."

# --- (ب) عامل Web Push (اختياري — يحتاج مفاتيح VAPID) -------------
if [ -n "${VAPID_PUBLIC_KEY:-}" ] && [ -n "${VAPID_PRIVATE_KEY:-}" ]; then
  ( python3 scripts/push_worker.py || log "تحذير: توقّف عامل Push." ) &
  log "عامل Web Push يعمل (مفاتيح VAPID مضبوطة)."
else
  log "مفاتيح VAPID غير مضبوطة — تخطّي عامل Push (إشعارات داخل التطبيق تعمل كالمعتاد)."
fi

# --- (د) الخادم في المقدمة ----------------------------------------
log "تشغيل خادم KOOORA PRO على المنفذ $PORT…"
exec python3 integration/api/server.py
