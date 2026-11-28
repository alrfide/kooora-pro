# الإطلاق المجاني على Render — خطوة بخطوة
### المسار الاحتياطي: بلا بطاقة، لكن الخدمة تنام بعد الخمول

> استخدم هذا المسار إن تعذّر Northflank لأي سبب. الفروق الصادقة:
> خدمة Render المجانية **تنام بعد 15 دقيقة** بلا طلبات وتستيقظ خلال
> ~دقيقة عند أول طلب، ونظام ملفاتها مؤقت، وذاكرتها 512MB (تكفي منصتنا
> بسهولة — نواة مكتبة قياسية). **لا تستخدم Render Postgres إطلاقاً**
> (قاعدته المجانية تنتهي بعد 30 يوماً) — إعدادنا يبقى على SQLite الداخلي
> ويعيد بناء بيانات المباريات تلقائياً بالمزامنة. الدليل العام في
> `docs/FREE-LAUNCH_AR.md`.

---

## الخطوة 1 — تجهيز مستودع GitHub

نفس خطوة المستودع في `docs/NORTHFLANK.md` (الخطوة 1) حرفياً: أنشئ مستودع
`kooora-pro` وارفع محتويات المشروع (~2.5MB، 274 ملفاً) **متخطياً**:
`originals/` و`database/*.db*` و`database/push_deliveries.json` وأي
`__pycache__` و`.env` و`*.zip`. تأكد أن `infra/deploy/render.yaml` موجود في الجذر —
Render سيقرأه تلقائياً في الخطوة 3.

## الخطوة 2 — توليد الأسرار (على جهازك)

```bash
python3 services/workers/create_admin_hash.py     # تجزئة كلمة مرور الإدارة
python3 services/workers/generate_vapid_keys.py   # سطرا VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY
```

الصق النواتج حرفياً في الخطوة 4 (حقول Render حرفية — علامات `$` في التجزئة
آمنة هنا).

## الخطوة 3 — إنشاء الخدمة من الـBlueprint

1. سجّل في [render.com](https://render.com) بـGitHub — **لا بطاقة مطلوبة**
   للخطة المجانية.
2. من لوحة التحكم: **New ← Blueprint**، اربط مستودع `kooora-pro` ووافِق.
   سيقرأ Render ملف `infra/deploy/render.yaml` وينشئ خدمة ويب مجانية واحدة
   (`kooora-pro`) من `infra/docker/Dockerfile.free`.
   - بديل يدوي: **New ← Web Service** ← اختر المستودع ← **Language: Docker**
     ← **Dockerfile Path:** `infra/docker/Dockerfile.free` ← **Instance Type: Free**.

## الخطوة 4 — ملء الأسرار (Dashboard ← الخدمة ← Environment)

المتغيرات ذات `sync: false` في الـBlueprint تنتظرك هنا. املأ:

| المتغير | القيمة |
|---|---|
| `ADMIN_PASSWORD_PBKDF2` | التجزئة من الخطوة 2 |
| `VAPID_PUBLIC_KEY` | من الخطوة 2 |
| `VAPID_PRIVATE_KEY` | من الخطوة 2 |
| `VAPID_SUBJECT` | `mailto:بريدك-الحقيقي` |
| `PUBLIC_DOMAIN` | يُملأ في الخطوة 6 |

(القيم غير السرية — `DATA_PROVIDER=espn` و`APP_TOPOLOGY=single`
و`KOOORA_PRIMARY_BACKEND=sqlite` و`MONETIZATION_MODE=off` — تأتي من
الـBlueprint جاهزة.)

## الخطوة 5 — أول نشر

اضغط **Manual Deploy ← Deploy latest commit** إن لم يبدأ تلقائياً. في
السجلات سترى `[free-launch] مخزن فارغ — بدء المزامنة الأولى…` ثم تشغيل
الخادم. أول بناء + مزامنة قد يستغرقان عدة دقائق.

## الخطوة 6 — ضبط النطاق وإعادة النشر

1. انسخ رابط الخدمة (شكله `https://kooora-pro.onrender.com` — قد يختلف
   الاسم إن كان محجوزاً؛ خذ الرابط الفعلي من اللوحة).
2. في **Environment** ضع `PUBLIC_DOMAIN` = النطاق **بدون** `https://`
   (مثال: `kooora-pro.onrender.com`) واحفظ — سيعيد Render النشر تلقائياً،
   أو نفّذ **Manual Deploy** بنفسك.

## الخطوة 7 — التحقق

- `https://<نطاقك>/api/health` ← ‏`"mode": "live"` (إن وجدت الخدمة نائمة،
  انتظر ~دقيقة حتى تستيقظ ثم أعد التحميل).
- `https://<نطاقك>/api/health/ready` ← ‏`"ready": true`، `single_instance`.
- الصفحة الرئيسية بمباريات حقيقية + `/widget/today`.
- ثم قائمة فحص يوم الإطلاق في `docs/FREE-LAUNCH_AR.md` (وفيها إغلاق
  بوابة المرحلة 6 عبر تنبيه هاتف حقيقي على هذا الرابط العام).

> تذكير تشغيلي: كل إعادة نشر على Render تبدأ من نظام ملفات فارغ، فتُعاد
> المزامنة الأولى تلقائياً (بيانات المباريات ترجع كاملة)، لكن حسابات
> الجماهير وتقارير غرفة الأخبار المنشورة تُصفَّر — انظر جدول المقايضات
> الصادق في الدليل العام قبل أن تعتمد هذا المسار منصةً دائمة.
