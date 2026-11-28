# خريطة المشروع وتدقيق إعادة التصميم الشاملة — KOOORA PRO

_المرحلة 1 من مهمة إعادة التصميم (2026-11-28). هذا الملف هو المرجع الذي تُبنى عليه المراحل التالية: ما هو موجود فعلاً، وما ينقص، وما لا تدعمه البيانات — بلا تجميل._

## 1) البنية الحالية

- **الواجهة العامة** `apps/web/` — تطبيق صفحة واحدة (SPA) بلا أدوات بناء:
  - `index.html` ‏(21,029 بايت) — 11 قسماً: matches, leagues, news, calendar, directory, club-hub, predictions, scouting, fan, community, about + شريط سفلي للهاتف (مباريات/تقويم/استكشاف/حسابي).
  - `app.js` ‏(115,205 بايت) — كل العرض والتفاعل في ملف واحد (renderFeed, renderLeagueList, renderCalendar, renderNews, openTeamHub, loadPlayerProfile, loadFanWorkspace, loadPublicStats, loadRatingsPanels, loadEloPanel, loadBroadcastGuide...).
  - `style.css` ‏(36,310 بايت) — متغيرات ألوان موجودة (--green, --amber, --navy, --panel...) وهوية «Stadium Night» داكنة.
  - `teams-ar.json` أسماء الفرق بالعربية (تُحمّل كسولاً)، `monetization.js` (مغلق افتراضياً)، `service-worker.js` (قشرة v46)، `offline.html`، manifest PWA.
- **واجهة الإدارة** `apps/admin/` — `index.html` + `admin.js` ‏(18,637) + `style.css` ‏(37,749). تطبيق مستقل يُبنى بصورة Docker منفصلة (غير منشور كخدمة بعد).
- **الخادم** `services/api/` — بوابة بايثون بلا تبعيات خارجية، بنية مجالات (matches, leagues, teams, players, news, community, ratings, auth, admin, system) + محرك بيانات حرة + مزامنة.
- **مكوّنات UI** `packages/ui-kit/component-manifest.json` — قاعدة المشروع: أي قسم جديد يجب تسجيله هنا قبل شحنه، ولكل قسم جذر وعارض واحد.

## 2) واجهات API — 126 مساراً مُصدَّراً (/api/v1) + 31 معالج توافق قديم

- **المباريات**: matches, matches/{id}, matches/{id}/center, matches/{id}/h2h, events, calendar, stream (بث حي SSE).
- **البطولات والفرق واللاعبون**: leagues, catalog/leagues|teams|players (+/{id}), teams, teams/{id}/hub, hub/teams, hub/leagues, hub/players, hub/players/{id}, hub/players/{id}/intelligence, hub/players/compare, hub/talent.
- **الإحصائيات**: stats/standings, stats/top-scorers, stats/top-assists, stats/rankings, ratings/match, ratings/season, ratings/team-of-the-week, ratings/methodology, analytics/match, predictions/match, predictions/evaluate, scouting/players, scouting/players/similar, scouting/teams/{id}, players/profile.
- **الأخبار**: news, reports (تقارير غرفة الأخبار)، broadcast/guide, broadcast/match.
- **الانتقالات**: hub/transfers (قراءة) + admin/hub/transfers (إدخال إداري).
- **المستخدم**: auth/register|login|logout, account/me, favorites (+remove), notifications (+read), notification-preferences, personalized/home, push/config|subscribe|unsubscribe|subscriptions, premium/* (مغلق), monetization/config.
- **المجتمع**: community/posts, comments, likes, reactions, polls (+vote), chat/{match_id} (+stream), ratings, follow/block/mute, reports, badges, users/{username}.
- **الإدارة**: admin/login|logout|me|summary|audit|monitoring|reports(+generate), admin/matches, admin/events, admin/broadcast/*, admin/integration/*, admin/community/*, admin/push/test, admin/monetization/subscriptions.
- **النظام**: health, health/ping, health/ready, search, docs, openapi.json, integration/status.

## 3) مصادر البيانات الحقيقية

| المصدر | الدور | الحالة |
|---|---|---|
| ESPN (غير رسمي) | نتائج ومواعيد 22 بطولة، أحداث وتشكيلات وإحصائيات مباريات | يعمل |
| OpenLigaDB | كرة ألمانية + مطابقة مستقلة | يعمل |
| football.json (CC0) | تاريخ 2010–2026 (8,021 مباراة مخزّنة عند آخر نشر) | يعمل |
| TheSportsDB (مفتاح مجاني) | بيانات وصفية فقط: شعارات، ملاعب، تشكيلات، سير لاعبين — أبداً نتائج | يعمل |
| غرفة الأخبار الداخلية | تقارير مباريات مولّدة من بيانات مخزّنة ومتحقق منها رقمياً | يعمل |
| إدخال إداري | الانتقالات، دليل البث، مباريات يدوية | يعمل (يدوي) |

## 4) خريطة الصفحات المطلوبة مقابل الواقع

| الصفحة المطلوبة | الحالة | ملاحظة |
|---|---|---|
| الرئيسية | موجودة جزئياً | أقسام متفرقة في صفحة واحدة؛ تحتاج إعادة بناء كاملة بالأقسام المطلوبة |
| المباريات | موجودة | تبويبات (الكل/مباشر/اليوم/قادم/نتائج) + تجميع بالبطولات؛ تحتاج صفحة مستقلة وفلاتر دولة/بطولة وبحث |
| تفاصيل المباراة | موجودة | مركز مباراة غني (أحداث، تشكيلات، إحصائيات، H2H، تقييمات، تحليلات)؛ تحتاج صفحة/عرضاً معاد تصميمه بتبويبات |
| البطولات والدوريات | موجودة جزئياً | قائمة + صفحات بطولة عبر الروابط العميقة؛ تحتاج صفحة بطولة مستقلة كاملة |
| ترتيب الفرق | موجودة عبر API | stats/standings جاهز؛ العرض الحالي داخل الأقسام — يحتاج صفحة/تبويب ترتيب واضح بمناطق التأهل والهبوط |
| الفريق | موجودة | club-hub بتبويبات (نظرة/تشكيلة/مباريات/نتائج)؛ تحتاج إعادة تصميم وإضافة أخبار الفريق وإحصائيات الموسم |
| اللاعب | موجودة | ملف لاعب + ذكاء لاعب ومقارنات؛ تحتاج صفحة معاد تصميمها |
| الأخبار | موجودة | قائمة + تقارير؛ تحتاج تصنيفات وصفحة خبر مستقلة وذات صلة |
| الانتقالات | البيانات موجودة، الصفحة مفقودة | جدول حقيقي يُغذّى إدارياً (قد يكون فارغاً في الإنتاج) — تُبنى الصفحة بحالة فراغ صادقة، لا بيانات مخترعة |
| الفيديوهات | **غير مدعومة** | لا يوجد أي مصدر فيديو أو endpoint — لا تُبنى صفحة وهمية؛ موثّق هنا كقيد |
| الإحصائيات | موجودة جزئياً | هدافون وصانعو أهداف وتصنيفات وتقييمات Elo؛ تحتاج صفحة إحصائيات موحدة |
| البحث | موجود | /api/v1/search + قسم directory؛ يحتاج واجهة بحث شاملة بنتائج مصنفة وروابط |
| المفضلة | موجودة | favorites + personalized/home؛ تحتاج صفحة مفضلة واضحة |
| حساب المستخدم | موجود | تسجيل/دخول/إشعارات/تفضيلات/لغة؛ يحتاج إعادة تصميم صفحة الحساب والإعدادات |
| لوحة الإدارة | موجودة (تطبيق مستقل) | إدارة أخبار وبطولات وفرق ولاعبين ومستخدمين ومصادر؛ تحتاج إعادة تصميم بنفس الهوية — وغير منشورة كخدمة بعد |

## 5) قيود صلبة يجب احترامها أثناء إعادة التصميم

1. **ميزانية أداء CI** (`packages/config/performance-budget.json`): app.js ≤ 120KB (الحالي 115.2KB — هامش 4.8KB فقط)، style.css ≤ 40KB (الحالي 36.3KB)، index.html ≤ 22KB (الحالي 21KB). إعادة البناء الشاملة **تستحيل داخل ملف واحد** — الحل المعتمد: تقسيم app.js إلى وحدات عرض تُحمّل عند الطلب حسب الصفحة، وإعادة كتابة CSS بنظام تصميم موحّد أنحف.
2. **ممنوع الأصول الخارجية وقت التشغيل** (no_remote_runtime_assets) — الخطوط العربية (Cairo / IBM Plex Sans Arabic) تُستضاف ذاتياً داخل المشروع، لا من Google Fonts.
3. **قاعدة بيان المكوّنات**: كل قسم/صفحة جديدة تُسجّل في `packages/ui-kit/component-manifest.json`.
4. اختبارات قائمة تمس الواجهة مباشرة (test_frontend_performance, test_mobile_pwa, test_phase6_frontend_perf, test_phase1_layout, e2e smoke, SEO) — يجب أن تبقى خضراء أو تُحدّث فقط حيث يتغيّر العقد تصميمياً بقصد، مع توثيق السبب.
5. لا حذف لأي وظيفة تعمل؛ لا كسر لأي مسار API؛ لا بيانات وهمية؛ أزرار شكلية ممنوعة.
6. روابط عميقة وSEO قائمة (صفحات كيانات مولّدة خادمياً + sitemap) — إعادة التصميم لا تمسّها إلا بتحسين.

## 6) خطة التنفيذ المعتمدة (مراحل المهمة 2–8)

1. **الهوية والمكوّنات**: نظام تصميم موحّد (ألوان داكنة + ذهبي/أخضر رياضي، خط عربي مستضاف ذاتياً، رموز موحدة، بطاقات، حالات تحميل/فراغ/خطأ) + تقسيم الواجهة إلى وحدات صفحات.
2. **الرئيسية** بالأقسام المطلوبة كلها (مباشر، اليوم، بطولات، أخبار، قادمة، ترتيب، لاعبون، إحصائيات، انتقالات — والأكثر مشاهدة من بيانات حقيقية فقط).
3. **المباريات وتفاصيلها** (فلاتر، بحث، تبويبات مركز المباراة).
4. **البطولات والترتيب والفرق واللاعبون**.
5. **الأخبار والانتقالات** (والفيديوهات موثقة كغير مدعومة).
6. **الحساب والمفضلة والإعدادات**.
7. **الإدارة بنفس الهوية + اختبارات شاملة + نشر مرحلي مع CI أخضر عند كل مرحلة**.
