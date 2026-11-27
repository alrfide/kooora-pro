#!/bin/sh
# ============================================================
# KOOORA PRO — مشغّل الإطلاق المجاني (حاوية واحدة / نسخة واحدة)
# ============================================================
# يُستخدم كنقطة دخول لصورة free/Dockerfile.free على المنصات المجانية
# (Northflank Sandbox أساساً، وRender Free احتياطياً). يقوم بـ:
#   (أ) مزامنة ESPN أولى عند بدء فارغ — قبل تشغيل الخادم، حتى لا
#       تُزرع مباريات Demo في مخزن فارغ (init_db يزرعها عند الفراغ).
#   (ب) تشغيل عامل توصيل Web Push في الخلفية إن وُجدت مفاتيح VAPID.
#   (ج) حلقة صيانة داخل العملية: إعادة مزامنة كل 15 دقيقة (نفس إيقاع
#       deploy/systemd/kooora-sync.timer) + إثراء بيانات اللاعبين.
#       كل المزامنات Idempotent — إعادة التشغيل لا تكرّر شيئاً.
#   (د) تشغيل خادم الـAPI في المقدمة على $PORT (تحقنه المنصة).
# فشل أي مزامنة لا يمنع إقلاع الخادم أبداً: يخدم ما لديه (بيانات
# مخزّنة أو Demo موسومة بوضوح) وتعيد الحلقة المحاولة بعد 15 دقيقة.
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

# --- (ج) حلقة الصيانة: إثراء لاعبين الآن، ثم إعادة مزامنة كل 15 دقيقة
(
  python3 scripts/sync_player_data.py >/dev/null 2>&1 || true
  while true; do
    sleep 900
    python3 scripts/sync_espn.py >/dev/null 2>&1 || true
    python3 scripts/sync_player_data.py >/dev/null 2>&1 || true
  done
) &
log "حلقة الصيانة تعمل (إعادة مزامنة كل 15 دقيقة)."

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
