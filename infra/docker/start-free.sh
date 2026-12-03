#!/bin/sh
# ============================================================
# KOOORA PRO — مشغّل الإطلاق المجاني (حاوية واحدة / نسخة واحدة)
# ============================================================
# يُستخدم كنقطة دخول لصورة infra/docker/Dockerfile.free على المنصات المجانية
# (Northflank Sandbox أساساً، وRender Free احتياطياً). يقوم بـ:
#   (أ) مزامنة ESPN أولى عند بدء فارغ — في الخلفية بعد إقلاع الخادم،
#       حتى يستمع الخادم على المنفذ فوراً (المنصة تقتل الحاوية التي
#       تتأخر عن الاستجابة)؛ وتُحذف صفوف Demo بعد نجاحها.
#   (ب) تشغيل عامل توصيل Web Push في الخلفية إن وُجدت مفاتيح VAPID.
#   (ج) حلقة صيانة داخل العملية (Phase 2 — ميزانية ESPN مخفّضة):
#       أول مرور في الخلفية: بعد نفس قصير لإقلاع الخادم، يُستورد
#       football.json التاريخي (CC0) أولاً، ثم OpenLigaDB، ثم نافذة
#       ESPN ‏7 أيام للوراء (لاستعادة تشكيلات الأندية من التشكيلات
#       المخزنة بعد أي إعادة إقلاع تمسح المخزن المؤقت — الدورة 102)،
#       ثم إثراء اللاعبين — كلها بأولوية منخفضة (nice) ولا تعطّل
#       إقلاع الخادم.
#       ثم كل 30 دقيقة: نافذة ESPN القريبة فقط (اليوم وغداً)،
#       وكل 6 ساعات: النافذة الكاملة (−7..+7 أيام) + OpenLigaDB،
#       وكل 7 أيام: دفعة TheSportsDB الوصفية.
#       الميزانية: ≈3,432 طلب ESPN/يوم بدل ≈23,232 (التفاصيل في
#       docs/PROVIDERS.md). كل المزامنات Idempotent — لا تكرار.
#   (د) تشغيل خادم الـAPI في المقدمة على $PORT (تحقنه المنصة).
# فشل أي مزامنة لا يمنع إقلاع الخادم أبداً: يخدم ما لديه (بيانات
# مخزّنة أو Demo موسومة بوضوح) وتعيد الحلقة المحاولة في إيقاعها.
# ============================================================
set -u

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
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

# Postgres mode (persistent Neon store): GitHub Actions own the bulk
# refreshes (history / metadata / full fixture windows on schedules).
# The container must not re-run them: on the free instance the combined
# passes starve the server and drop live responses mid-body (cutover
# incident, 2026-11-29). Only the light 30-min recent ESPN window +
# player enrichment stay in-container for live freshness.
POSTGRES_MODE=0
[ "$KOOORA_PRIMARY_BACKEND" = "postgres" ] && POSTGRES_MODE=1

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
if [ "$POSTGRES_MODE" -eq 1 ]; then
  # The probe above reads the local SQLite file, which is always empty
  # in a fresh container — meaningless when the real store is Neon.
  NON_DEMO=1
  log "وضع Postgres: تخطّي مزامنة الإقلاع — المخزن الدائم تملؤه GitHub Actions."
fi

if [ "$NON_DEMO" -eq 0 ]; then
  # Cycle 100 (2026-12-01): the initial sync used to run in the foreground
  # before the server started, so the container listened on $PORT only after
  # the whole ESPN window (~60 s, longer when ESPN is slow from the host's
  # network). Render judged the instance unhealthy before it ever served and
  # killed it in a restart loop (server_failed nonZeroExit, deploy
  # update_failed 15 s after build) — the site was fully down even though
  # the code boots fine locally. The server must listen FIRST; the sync fills
  # the store in the background, exactly like every maintenance-loop sync.
  log "مخزن فارغ — بدء المزامنة الأولى من ESPN في الخلفية (الخادم يقلع أولاً)…"
  (
    if python3 services/workers/sync_espn.py; then
      log "اكتملت المزامنة الأولى."
      # init_db seeds DEMO rows into an empty store whichever process opens
      # it first; once real fixtures have landed, drop them so a cold boot
      # never keeps demo fixtures alongside real ones.
      DATABASE_PATH="$DATABASE_PATH" python3 -c '
import os, sqlite3
p = os.environ["DATABASE_PATH"]
c = sqlite3.connect(p)
real = c.execute("SELECT COUNT(*) FROM matches WHERE source <> ?", ("demo",)).fetchone()[0]
if real > 0:
    c.execute("DELETE FROM events WHERE match_id IN (SELECT id FROM matches WHERE source = ?)", ("demo",))
    c.execute("DELETE FROM matches WHERE source = ?", ("demo",))
    c.commit()
print("demo cleanup: real matches=%d" % real)
' || true
    else
      log "تحذير: فشلت المزامنة الأولى — سيخدم الخادم بيانات Demo الموسومة وستعيد الحلقة المحاولة."
    fi
  ) &
else
  log "مخزن موجود ($NON_DEMO مباراة حقيقية) — تخطّي المزامنة الأولى."
fi

# --- (ج) حلقة الصيانة: مرور أول في الخلفية، ثم إيقاعات متدرجة ----
# Create the store schema NOW (fast, local, idempotent) so the background
# workers below never race the server's init_db on an empty store: the push
# worker queries `notifications` at startup and used to crash with
# "no such table" when the server had not created the tables yet (the old
# foreground boot sync used to create them first). Cycle 100.
# Append services/api to sys.path — never prepend/PYTHONPATH it: the repo's
# own services/api/http package would shadow stdlib http and break
# `import http.client` (same trap sync_espn.py documents).
python3 -c 'import sys; sys.path.append("services/api"); import server; server.init_db()' || true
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
  if [ "$POSTGRES_MODE" -eq 0 ]; then
    nice -n 10 python3 services/workers/sync_football_json.py >/dev/null 2>&1 || true
    nice -n 10 python3 services/workers/sync_openligadb.py >/dev/null 2>&1 || true
    nice -n 10 python3 services/workers/sync_thesportsdb.py >/dev/null 2>&1 || true
    # Cycle 102 (2026-12-03): a container restart wipes the ephemeral
    # sqlite store, and squads are derived from persisted ESPN lineups —
    # with the old 3-day-back window a club that had not played in 3 days
    # (Inter, PSG after the Dec-2 restart) showed an empty squad until it
    # played again. Fetch 7 days back in the first pass (and in the 6 h
    # tick below) so the next sync_player_data restores every club that
    # played within the last week, ~1 h after a restart.
    nice -n 10 python3 services/workers/sync_espn.py --days-back 7 >/dev/null 2>&1 || true
    nice -n 10 python3 services/workers/sync_player_data.py >/dev/null 2>&1 || true
  fi
  TICK=0
  while true; do
    sleep 1800
    TICK=$((TICK+1))
    # Every 30 min: RECENT ESPN window only (today..tomorrow =
    # 2 days x 22 leagues = 44 calls) + player enrichment. The full
    # 15-day window is no longer re-fetched on this cadence.
    nice -n 10 python3 services/workers/sync_espn.py --days-back 0 --days-forward 1 >/dev/null 2>&1 || true
    nice -n 10 python3 services/workers/sync_player_data.py >/dev/null 2>&1 || true
    # Cycle 111 (2026-12-03): incremental metadata top-up, 3 clubs per
    # tick. The boot pass runs the full metadata sync at once, but the
    # shared free TheSportsDB test key died partway through it after
    # the 06:15Z deploy (only 4 clubs landed, canonical froze at 34
    # entities, /api/hub/teams showed 4 clubs) and the next full run
    # is the 7-day batch -- too slow to heal. Three clubs per tick
    # (skip-existing, so only uncovered clubs cost quota) converges
    # the directory within ~2 days without re-creating the boot
    # burst. Postgres mode: Actions own the metadata sync -- skip.
    if [ "$POSTGRES_MODE" -eq 0 ]; then
      nice -n 10 python3 services/workers/sync_thesportsdb.py --limit 3 >/dev/null 2>&1 || true
    fi
    # Every 6 h (12 ticks): full ESPN window, 7 days back (15 x 22 =
    # 330 calls) + OpenLigaDB. Cycle 102: back 7, not the old default
    # back 3, so a post-restart refill reaches clubs whose last match
    # was up to a week ago (Inter/PSG case). Postgres mode: Actions
    # run the full window — skip in-container.
    if [ "$POSTGRES_MODE" -eq 0 ] && [ $((TICK % 12)) -eq 0 ]; then
      nice -n 10 python3 services/workers/sync_espn.py --days-back 7 >/dev/null 2>&1 || true
      nice -n 10 python3 services/workers/sync_openligadb.py >/dev/null 2>&1 || true
    fi
    # Every 7 days (336 ticks): TheSportsDB club metadata batch.
    if [ "$POSTGRES_MODE" -eq 0 ] && [ $((TICK % 336)) -eq 0 ]; then
      nice -n 10 python3 services/workers/sync_thesportsdb.py >/dev/null 2>&1 || true
    fi
  done
) &
log "حلقة الصيانة تعمل (نافذة قريبة كل 30 دقيقة، كاملة كل 6 ساعات، وصفية كل 7 أيام)."

# --- (ب) عامل Web Push (اختياري — يحتاج مفاتيح VAPID) -------------
if [ -n "${VAPID_PUBLIC_KEY:-}" ] && [ -n "${VAPID_PRIVATE_KEY:-}" ]; then
  ( python3 services/workers/push_worker.py || log "تحذير: توقّف عامل Push." ) &
  log "عامل Web Push يعمل (مفاتيح VAPID مضبوطة)."
else
  log "مفاتيح VAPID غير مضبوطة — تخطّي عامل Push (إشعارات داخل التطبيق تعمل كالمعتاد)."
fi

# --- (د) الخادم في المقدمة ----------------------------------------
log "تشغيل خادم KOOORA PRO على المنفذ $PORT…"
exec python3 -m services.api.server
