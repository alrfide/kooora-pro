const langs=['ar','en','fr','es','de','it','pt','tr','ru','zh-Hans','zh-Hant','ja','ko','nl','id','hi'];
const names={ar:'العربية',en:'English',fr:'Français',es:'Español',de:'Deutsch',it:'Italiano',pt:'Português',tr:'Türkçe',ru:'Русский','zh-Hans':'简体中文','zh-Hant':'繁體中文',ja:'日本語',ko:'한국어',nl:'Nederlands',id:'Bahasa Indonesia',hi:'हिन्दी'};
const dict={
en:{matches:'Matches',news:'News',leagues:'Competitions',directory:'Directory',directoryTitle:'Explore the football directory',directoryNote:'Browse imported teams, leagues and players. Profiles show only stored records and their known source.',standingsTitle:'Stored league tables',scorersTitle:'Top scorers',about:'About',eyebrow:'THE GLOBAL FOOTBALL CENTRE',headline:'Every match.<br><em>One destination.</em>',intro:'Live scores, fixtures and results from the world of football.',explore:'Explore matches ↓',matchday:'MATCH CENTRE',today:'Matches & results',refresh:'↻ Refresh',competitions:'COMPETITIONS',follow:'Follow the game worldwide.',abouttext:'A global football platform. Demo fixtures are clearly labelled; live scores require a licensed data provider key.',footer:'Football, without borders.'},
ar:{matches:'المباريات',news:'الأخبار',leagues:'البطولات',directory:'دليل الكرة',directoryTitle:'اكتشف دليل كرة القدم',directoryNote:'تصفح الفرق والبطولات واللاعبين المستوردين. تعرض الملفات البيانات المحفوظة ومصادرها المعروفة فقط.',standingsTitle:'ترتيب البطولات المحفوظ',scorersTitle:'الهدافون',about:'حول المنصة',eyebrow:'مركز كرة القدم العالمي',headline:'كل المباريات.<br><em>في مكان واحد.</em>',intro:'النتائج والمواعيد والتحديثات من عالم كرة القدم.',explore:'استكشف المباريات ↓',matchday:'مركز المباريات',today:'المباريات والنتائج',refresh:'↻ تحديث',competitions:'البطولات',follow:'تابع اللعبة حول العالم.',abouttext:'منصة كرة قدم عالمية. مباريات العرض التجريبي محددة بوضوح؛ النتائج المباشرة تتطلب مفتاح مزود بيانات مرخصاً.',footer:'كرة القدم بلا حدود.'},
fr:{matches:'Matchs',leagues:'Compétitions',about:'À propos',eyebrow:'LE CENTRE MONDIAL DU FOOTBALL',headline:'Chaque match.<br><em>Une destination.</em>',intro:'Scores, calendriers et résultats du football mondial.',explore:'Voir les matchs ↓',matchday:'CENTRE DES MATCHS',today:'Matchs et résultats',refresh:'↻ Actualiser',competitions:'COMPÉTITIONS',follow:'Suivez le football partout.',abouttext:'Les matchs de démonstration sont identifiés. Les scores en direct nécessitent une clé fournisseur autorisée.',footer:'Le football sans frontières.'},
es:{matches:'Partidos',leagues:'Competiciones',about:'Acerca de',eyebrow:'EL CENTRO MUNDIAL DEL FÚTBOL',headline:'Cada partido.<br><em>Un destino.</em>',intro:'Marcadores, calendarios y resultados del fútbol mundial.',explore:'Ver partidos ↓',matchday:'CENTRO DE PARTIDOS',today:'Partidos y resultados',refresh:'↻ Actualizar',competitions:'COMPETICIONES',follow:'Sigue el fútbol en todo el mundo.',abouttext:'Los partidos de demostración están identificados. Los resultados en directo requieren una clave autorizada.',footer:'Fútbol sin fronteras.'},
de:{matches:'Spiele',leagues:'Wettbewerbe',about:'Über uns',eyebrow:'DAS GLOBALE FUSSBALLZENTRUM',headline:'Jedes Spiel.<br><em>Ein Ziel.</em>',intro:'Live-Ergebnisse, Spielpläne und Resultate aus aller Welt.',explore:'Spiele entdecken ↓',matchday:'SPIELZENTRUM',today:'Spiele & Ergebnisse',refresh:'↻ Aktualisieren',competitions:'WETTBEWERBE',follow:'Fußball weltweit verfolgen.',abouttext:'Demospiele sind gekennzeichnet. Live-Ergebnisse benötigen einen lizenzierten API-Schlüssel.',footer:'Fußball ohne Grenzen.'},
it:{matches:'Partite',leagues:'Competizioni',about:'Informazioni',eyebrow:'IL CENTRO MONDIALE DEL CALCIO',headline:'Ogni partita.<br><em>Un’unica destinazione.</em>',intro:'Risultati, calendari e punteggi del calcio mondiale.',explore:'Scopri le partite ↓',matchday:'CENTRO PARTITE',today:'Partite e risultati',refresh:'↻ Aggiorna',competitions:'COMPETIZIONI',follow:'Segui il calcio nel mondo.',abouttext:'Le partite demo sono segnalate. I risultati in diretta richiedono una chiave API autorizzata.',footer:'Calcio senza confini.'},
pt:{matches:'Jogos',leagues:'Competições',about:'Sobre',eyebrow:'O CENTRO GLOBAL DO FUTEBOL',headline:'Cada jogo.<br><em>Um só destino.</em>',intro:'Resultados, calendários e jogos do futebol mundial.',explore:'Ver jogos ↓',matchday:'CENTRO DE JOGOS',today:'Jogos e resultados',refresh:'↻ Atualizar',competitions:'COMPETIÇÕES',follow:'Acompanhe o futebol mundial.',abouttext:'Jogos de demonstração estão identificados. Resultados ao vivo exigem uma chave de API licenciada.',footer:'Futebol sem fronteiras.'},
tr:{matches:'Maçлар',leagues:'Turnuvalar',about:'Hakkında',eyebrow:'KÜRESEL FUTBOL MERKEZİ',headline:'Her maç.<br><em>Tek adres.</em>',intro:'Dünya futbolundan skorlar, fikstürler ve sonuçlar.',explore:'Maçları keşfet ↓',matchday:'MAÇ MERKEZİ',today:'Maçlar ve sonuçlar',refresh:'↻ Yenile',competitions:'TURNUVALAR',follow:'Futbolu dünyayla takip edin.',abouttext:'Demo maçlar açıkça işaretlenir. Canlı skorlar lisanslı veri sağlayıcı anahtarı gerektirir.',footer:'Sınırsız futbol.'},
ru:{matches:'Матчи',leagues:'Турниры',about:'О проекте',eyebrow:'ГЛОБАЛЬНЫЙ ФУТБОЛЬНЫЙ ЦЕНТР',headline:'Каждый матч.<br><em>В одном месте.</em>',intro:'Счёт, расписание и результаты мирового футбола.',explore:'Смотреть матчи ↓',matchday:'ЦЕНТР МАТЧЕЙ',today:'Матчи и результаты',refresh:'↻ Обновить',competitions:'ТУРНИРЫ',follow:'Следите за футболом по всему миру.',abouttext:'Демо-матчи отмечены. Для live-результатов нужен лицензированный API-ключ.',footer:'Футбол без границ.'},
'zh-Hans':{matches:'比赛',leagues:'赛事',about:'关于',eyebrow:'全球足球中心',headline:'每一场比赛。<br><em>尽在一处。</em>',intro:'全球足球比分、赛程和赛果。',explore:'查看比赛 ↓',matchday:'比赛中心',today:'比赛与结果',refresh:'↻ 刷新',competitions:'赛事',follow:'关注世界各地的足球。',abouttext:'演示比赛均有明确标记。实时比分需要授权数据服务商密钥。',footer:'足球无国界。'},
'zh-Hant':{matches:'賽事',leagues:'賽事錦標',about:'關於',eyebrow:'全球足球中心',headline:'每一場比賽。<br><em>盡在一處。</em>',intro:'全球足球比分、賽程與賽果。',explore:'查看賽事 ↓',matchday:'比賽中心',today:'賽事與結果',refresh:'↻ 重新整理',competitions:'賽事',follow:'關注世界各地的足球。',abouttext:'示範賽事均有明確標示。即時比分需要授權資料供應商金鑰。',footer:'足球無國界。'},
ja:{matches:'試合',leagues:'大会',about:'概要',eyebrow:'グローバルサッカーセンター',headline:'すべての試合を。<br><em>ここひとつに。</em>',intro:'世界中のサッカーのスコア、日程、結果。',explore:'試合を見る ↓',matchday:'試合センター',today:'試合と結果',refresh:'↻ 更新',competitions:'大会',follow:'世界のサッカーを追いかけよう。',abouttext:'デモ試合は明示されています。ライブスコアには正規のAPIキーが必要です。',footer:'国境のないサッカー。'},
ko:{matches:'경기',leagues:'대회',about:'소개',eyebrow:'글로벌 축구 센터',headline:'모든 경기.<br><em>한 곳에서.</em>',intro:'세계 축구 점수, 일정 및 결과.',explore:'경기 보기 ↓',matchday:'매치 센터',today:'경기 및 결과',refresh:'↻ 새로고침',competitions:'대회',follow:'전 세계 축구를 만나보세요.',abouttext:'데모 경기는 명확히 표시됩니다. 실시간 점수에는 라이선스 API 키가 필요합니다.',footer:'국경 없는 축구.'},
nl:{matches:'Wedstrijden',leagues:'Competities',about:'Over ons',eyebrow:'HET WERELDWIJDE VOETBALCENTRUM',headline:'Elke wedstrijd.<br><em>Eén bestemming.</em>',intro:'Live scores, speelschema’s en uitslagen van over de hele wereld.',explore:'Bekijk wedstrijden ↓',matchday:'WEDSTRIJDENCENTRUM',today:'Wedstrijden en uitslagen',refresh:'↻ Vernieuwen',competitions:'COMPETITIES',follow:'Volg voetbal wereldwijd.',abouttext:'Demowedstrijden zijn duidelijk gemarkeerd. Live scores vereisen een gelicentieerde API-sleutel.',footer:'Voetbal zonder grenzen.'},
id:{matches:'Pertandingan',leagues:'Kompetisi',about:'Tentang',eyebrow:'PUSAT SEPAK BOLA GLOBAL',headline:'Setiap pertandingan.<br><em>Satu tujuan.</em>',intro:'Skor, jadwal, dan hasil sepak bola dunia.',explore:'Jelajahi pertandingan ↓',matchday:'PUSAT PERTANDINGAN',today:'Pertandingan & hasil',refresh:'↻ Muat ulang',competitions:'KOMPETISI',follow:'Ikuti sepak bola seluruh dunia.',abouttext:'Pertandingan demo diberi label. Skor langsung memerlukan kunci API berlisensi.',footer:'Sepak bola tanpa batas.'},
hi:{matches:'मैच',leagues:'प्रतियोगिताएँ',about:'परिचय',eyebrow:'वैश्विक फुटबॉल केंद्र',headline:'हर मैच।<br><em>एक ही जगह।</em>',intro:'दुनिया भर के फुटबॉल स्कोर, कार्यक्रम और परिणाम।',explore:'मैच देखें ↓',matchday:'मैच सेंटर',today:'मैच और परिणाम',refresh:'↻ रीफ़्रेश',competitions:'प्रतियोगिताएँ',follow:'दुनिया भर के फुटबॉल से जुड़े रहें।',abouttext:'डेमो मैच स्पष्ट रूप से चिह्नित हैं। लाइव स्कोर के लिए लाइसेंस प्राप्त API कुंजी चाहिए।',footer:'सीमाओं से परे फुटबॉल।'}};

/* Iteration 52: feed/match-centre vocabulary. en + ar are complete;
   other locales fall back to English for these keys via t(). */
Object.assign(dict.en,{tabAll:'All',tabLive:'Live',tabToday:'Today',tabUpcoming:'Upcoming',tabResults:'Results',liveNow:'Live now',matchCentreBtn:'Match centre',matchesWord:'matches',sourceWord:'Source',cachedWord:'Cached',loadingMatches:'Loading match data…',unableLoad:'Unable to load matches',timedOut:'Request timed out',showingSaved:'Showing saved matches',minOld:'min old',refreshFailed:'Refresh failed',offlineWord:'Offline',loadMore:'Load more matches',loadingMore:'Loading…',noMatches:'No matches returned by provider.',noMatchesFilter:'No matches in this view yet.',streamInterrupted:'Live update connection interrupted; reconnecting…',stNS:'Not started',stFT:'Full time',stHT:'Half time',st1H:'1st half',st2H:'2nd half',stLIVE:'Live',stPST:'Postponed',stCANC:'Cancelled',stABD:'Abandoned',stAET:'After extra time',stPEN:'Penalties',stET:'Extra time',stBT:'Break time',demoBadge:'DEMO',mdLoading:'Loading match centre and stored head-to-head history…',mdTitle:'MATCH CENTRE',close:'Close',eventsTitle:'Match events',noEvents:'No stored event data for this match.',h2hTitle:'Head-to-head',winsWord:'wins',drawsWord:'draws',h2hSample:'{a} completed results in a sample of {b} stored matches.',noH2H:'No earlier meetings are stored.',assistWord:'Assist',lineupsTitle:'Lineups & formations',formationNA:'Formation not supplied',noPlayers:'No player list supplied',unknownName:'Unknown',noLineups:'No verified lineups imported.',statsTitle:'Team statistics',noStatsSupplied:'No statistics supplied',noTeamStats:'No verified team statistics imported.',shotMapTitle:'Shot map',noShots:'No shot coordinates supplied by the data source.',ratingsTitle:'Player ratings',noRatings:'No verified player ratings imported.',playerFallback:'Player',analyticsTitle:'MATCH ANALYTICS · PERSISTED DATA ONLY',estXg:'est. xG',scoredWord:'scored',modelWord:'model',backtestWord:'backtest MAE',teamMatchesWord:'team-matches',timelineNote:'Timeline: real recorded events only (green goals · yellow/red cards · grey substitutions).',broadcastGuide:'Broadcast guide',commentatorWord:'Commentator',playerProfile:'PLAYER PROFILE',loadingProfile:'Loading player profile…',appsWord:'appearances',startsWord:'starts',goalsWord:'goals',assistsWord:'assists',yellowWord:'yellow',redWord:'red',playerCoverage:'Player data persisted for {a} of {b} finished matches.',notSupplied:'Not supplied by this source',calLoading:'Loading fixtures…',calEmpty:'No fixtures stored in this date range.',calPick:'Choose a date range to browse stored fixtures.',newsUnavailable:'News is unavailable right now.',storiesWord:'stories',notifUnsupported:'This browser does not support notifications.',notifDenied:'Browser notifications were not enabled.',pushSaved:'Push subscription saved. Delivery still requires the server VAPID sender to be configured.',pushEnabledOpen:'Browser alerts enabled while KOOORA PRO is open. Background push needs VAPID sender configuration.',dockMatches:'Matches',dockCalendar:'Calendar',dockExplore:'Explore',dockMine:'My KOOORA',collapseWord:'Collapse league',expandWord:'Expand league',leaguePageWord:'League page'});
Object.assign(dict.ar,{tabAll:'الكل',tabLive:'مباشر',tabToday:'اليوم',tabUpcoming:'القادم',tabResults:'النتائج',liveNow:'مباشر الآن',matchCentreBtn:'مركز المباراة',matchesWord:'مباراة',sourceWord:'المصدر',cachedWord:'نسخة محفوظة',loadingMatches:'جارٍ تحميل بيانات المباريات…',unableLoad:'تعذر تحميل المباريات',timedOut:'انتهت مهلة الطلب',showingSaved:'عرض المباريات المحفوظة',minOld:'دقيقة',refreshFailed:'فشل التحديث',offlineWord:'غير متصل',loadMore:'تحميل المزيد من المباريات',loadingMore:'جارٍ التحميل…',noMatches:'لا توجد مباريات متاحة من المزود حالياً.',noMatchesFilter:'لا توجد مباريات في هذا العرض بعد.',streamInterrupted:'انقطع اتصال التحديث المباشر؛ إعادة الاتصال…',stNS:'لم تبدأ',stFT:'انتهت',stHT:'بين الشوطين',st1H:'الشوط الأول',st2H:'الشوط الثاني',stLIVE:'مباشر',stPST:'مؤجلة',stCANC:'ملغاة',stABD:'موقوفة',stAET:'بعد الوقت الإضافي',stPEN:'ركلات ترجيح',stET:'وقت إضافي',stBT:'استراحة',demoBadge:'تجريبي',mdLoading:'جارٍ تحميل مركز المباراة وسجل المواجهات المحفوظة…',mdTitle:'مركز المباراة',close:'إغلاق',eventsTitle:'أحداث المباراة',noEvents:'لا توجد أحداث محفوظة لهذه المباراة.',h2hTitle:'المواجهات المباشرة',winsWord:'انتصارات',drawsWord:'تعادلات',h2hSample:'{a} نتيجة مكتملة ضمن عينة من {b} مباراة محفوظة.',noH2H:'لا توجد مواجهات سابقة محفوظة.',assistWord:'صناعة',lineupsTitle:'التشكيلات والخطط',formationNA:'الخطة غير متوفرة',noPlayers:'لا توجد قائمة لاعبين',unknownName:'غير معروف',noLineups:'لا توجد تشكيلات موثقة مستوردة.',statsTitle:'إحصائيات الفريقين',noStatsSupplied:'لا توجد إحصائيات',noTeamStats:'لا توجد إحصائيات موثقة مستوردة.',shotMapTitle:'خريطة التسديدات',noShots:'لا توجد إحداثيات تسديد من مصدر البيانات.',ratingsTitle:'تقييمات اللاعبين',noRatings:'لا توجد تقييمات لاعبين موثقة.',playerFallback:'لاعب',analyticsTitle:'تحليلات المباراة · بيانات محفوظة فقط',estXg:'xG تقديري',scoredWord:'سجل',modelWord:'النموذج',backtestWord:'خطأ الاختبار الرجعي MAE',teamMatchesWord:'مباراة-فريق',timelineNote:'الخط الزمني: أحداث حقيقية مسجلة فقط (أخضر أهداف · أصفر/أحمر بطاقات · رمادي تبديلات).',broadcastGuide:'دليل البث',commentatorWord:'المعلق',playerProfile:'ملف اللاعب',loadingProfile:'جارٍ تحميل ملف اللاعب…',appsWord:'مشاركة',startsWord:'أساسي',goalsWord:'أهداف',assistsWord:'صناعة',yellowWord:'إنذار',redWord:'طرد',playerCoverage:'بيانات اللاعب محفوظة لـ{a} من أصل {b} مباراة منتهية.',notSupplied:'غير متوفر من هذا المصدر',calLoading:'جارٍ تحميل المباريات…',calEmpty:'لا توجد مباريات محفوظة في هذا النطاق.',calPick:'اختر نطاق تاريخ لتصفح المباريات المحفوظة.',newsUnavailable:'الأخبار غير متاحة حالياً.',storiesWord:'خبرًا',notifUnsupported:'هذا المتصفح لا يدعم الإشعارات.',notifDenied:'لم يتم تفعيل إشعارات المتصفح.',pushSaved:'تم حفظ اشتراك الإشعارات — يتطلب الإرسال الخلفي إعداد مرسل VAPID على الخادم.',pushEnabledOpen:'تم تفعيل تنبيهات المتصفح أثناء فتح كووورة برو. الإشعارات الخلفية تتطلب إعداد VAPID.',dockMatches:'المباريات',dockCalendar:'التقويم',dockExplore:'استكشف',dockMine:'حسابي',collapseWord:'طي البطولة',expandWord:'توسيع البطولة',leaguePageWord:'صفحة البطولة'});
/* Phase 6: freshness, error/retry and Elo vocabulary (en + ar complete;
   other locales fall back to English via t()). */
Object.assign(dict.en,{updatedWord:'Last updated',staleWord:'Stale — refreshing in the background',retryWord:'Retry',loadErrorWord:'Something went wrong while loading this section.',statsLoading:'Loading stored statistics…',newsLoading:'Loading news…',calError:'Could not load fixtures for this range.',generatedWord:'Generated',eloTitle:'Team Elo ratings & model comparison',eloNote:'Elo ratings are computed locally from stored completed results only — no external rating feed is used. The comparison scores every model on exactly the same walk-forward test matches, so the numbers are directly comparable.',eloLoadBtn:'Load Elo ratings & compare models',eloIdle:'Press the button to compute ratings from stored history.',eloLoading:'Computing Elo ratings from stored results…',eloEmpty:'Not enough stored completed results for Elo ratings yet.',eloAsOf:'Ratings as of',eloTeamsWord:'teams',compareTitle:'Model comparison — same test matches',accuracyWord:'Accuracy',brierWord:'Brier',logLossWord:'Log loss',testMatchesWord:'Test matches',eloError:'Elo ratings are unavailable right now.',hubError:'Could not load this club page.',teamWord:'Team',ratingWord:'Elo rating'});
Object.assign(dict.ar,{updatedWord:'آخر تحديث',staleWord:'بيانات قديمة — جارٍ التحديث في الخلفية',retryWord:'إعادة المحاولة',loadErrorWord:'حدث خطأ أثناء تحميل هذا القسم.',statsLoading:'جارٍ تحميل الإحصائيات المحفوظة…',newsLoading:'جارٍ تحميل الأخبار…',calError:'تعذر تحميل مباريات هذا النطاق.',generatedWord:'أُنشئت',eloTitle:'تصنيف Elo للفرق ومقارنة النماذج',eloNote:'يُحسب تصنيف Elo محلياً من النتائج المكتملة المحفوظة فقط — لا يُستخدم أي مصدر تصنيف خارجي. وتُقيَّم كل النماذج على نفس مباريات الاختبار المتسلسلة زمنياً، لذا الأرقام قابلة للمقارنة مباشرة.',eloLoadBtn:'عرض تصنيف Elo ومقارنة النماذج',eloIdle:'اضغط الزر لحساب التصنيف من السجل المحفوظ.',eloLoading:'جارٍ حساب تصنيف Elo من النتائج المحفوظة…',eloEmpty:'لا توجد نتائج مكتملة محفوظة كافية لحساب تصنيف Elo بعد.',eloAsOf:'التصنيف حتى',eloTeamsWord:'فريقاً',compareTitle:'مقارنة النماذج — نفس مباريات الاختبار',accuracyWord:'الدقة',brierWord:'برير',logLossWord:'خسارة لوغاريتمية',testMatchesWord:'مباريات الاختبار',eloError:'تصنيف Elo غير متاح حالياً.',hubError:'تعذر تحميل صفحة هذا النادي.',teamWord:'الفريق',ratingWord:'تصنيف Elo'});
/* Iteration 52 shared render state: the last payloads stay in memory so a
   language switch re-renders every dynamic surface instantly, offline. */
let currentLang='en',feedData=null,lastCalendarData=null,lastNewsData=null;
let feedFilter='all',feedPage=1,feedMoreBusy=false;
const collapsedLeagues=new Set();
let teamsAr=null,teamsArPending=null;
/*__PURE__*/
const LEAGUE_NAMES={'eng.1':{en:'Premier League',ar:'الدوري الإنجليزي الممتاز'},'esp.1':{en:'La Liga',ar:'الدوري الإسباني'},'ita.1':{en:'Serie A',ar:'الدوري الإيطالي'},'ger.1':{en:'Bundesliga',ar:'الدوري الألماني'},'fra.1':{en:'Ligue 1',ar:'الدوري الفرنسي'},'uefa.champions':{en:'UEFA Champions League',ar:'دوري أبطال أوروبا'},'usa.1':{en:'MLS',ar:'الدوري الأمريكي'},'ksa.1':{en:'Saudi Pro League',ar:'الدوري السعودي للمحترفين'},'uefa.europa':{en:'UEFA Europa League',ar:'الدوري الأوروبي'},'uefa.europa.conf':{en:'UEFA Conference League',ar:'دوري المؤتمر الأوروبي'},'eng.2':{en:'Championship',ar:'دوري البطولة الإنجليزية'},'ned.1':{en:'Eredivisie',ar:'الدوري الهولندي'},'por.1':{en:'Primeira Liga',ar:'الدوري البرتغالي'},'tur.1':{en:'Süper Lig',ar:'الدوري التركي'},'bra.1':{en:'Brasileirão Série A',ar:'الدوري البرازيلي'},'arg.1':{en:'Liga Profesional',ar:'الدوري الأرجنتيني'},'mex.1':{en:'Liga MX',ar:'الدوري المكسيكي'},'conmebol.libertadores':{en:'Copa Libertadores',ar:'كوبا ليبرتادوريس'},'sco.1':{en:'Scottish Premiership',ar:'الدوري الاسكتلندي الممتاز'},'bel.1':{en:'Belgian Pro League',ar:'الدوري البلجيكي'},'eng.fa':{en:'FA Cup',ar:'كأس الاتحاد الإنجليزي'},'esp.copa_del_rey':{en:'Copa del Rey',ar:'كأس ملك إسبانيا'}};
const LEAGUE_NAME_TO_SLUG={};for(const _slug of Object.keys(LEAGUE_NAMES))LEAGUE_NAME_TO_SLUG[LEAGUE_NAMES[_slug].en]=_slug;
const COUNTRY_AR={'England':'إنجلترا','Spain':'إسبانيا','Italy':'إيطاليا','Germany':'ألمانيا','France':'فرنسا','Europe':'أوروبا','USA':'الولايات المتحدة','Saudi Arabia':'السعودية','Netherlands':'هولندا','Portugal':'البرتغال','Türkiye':'تركيا','Brazil':'البرازيل','Argentina':'الأرجنتين','Mexico':'المكسيك','South America':'أمريكا الجنوبية','Scotland':'اسكتلندا','Belgium':'بلجيكا'};
const LEAGUE_PRIORITY_AR=['ksa.1','eng.1','esp.1','ita.1','ger.1','fra.1','uefa.champions','uefa.europa','uefa.europa.conf','ned.1','por.1','tur.1','bel.1','sco.1','eng.2','usa.1','bra.1','arg.1','mex.1','conmebol.libertadores','eng.fa','esp.copa_del_rey'];
const LEAGUE_PRIORITY_DEFAULT=['eng.1','uefa.champions','esp.1','ita.1','ger.1','fra.1','ksa.1','uefa.europa','uefa.europa.conf','ned.1','por.1','tur.1','bel.1','sco.1','eng.2','usa.1','bra.1','arg.1','mex.1','conmebol.libertadores','eng.fa','esp.copa_del_rey'];
const LIVE_STATUSES=['1H','2H','HT','ET','BT','P','LIVE'];
const FINISHED_STATUSES=['FT','AET','PEN'];
const STATUS_LABEL_KEY={NS:'stNS',FT:'stFT',HT:'stHT','1H':'st1H','2H':'st2H',LIVE:'stLIVE',PST:'stPST',CANC:'stCANC',ABD:'stABD',AET:'stAET',PEN:'stPEN',ET:'stET',BT:'stBT'};
function isLiveMatch(m){return LIVE_STATUSES.includes(String(m&&m.status||'').toUpperCase());}
function isFinishedMatch(m){return FINISHED_STATUSES.includes(String(m&&m.status||'').toUpperCase());}
function leagueKeyOf(m){if(!m)return 'other';if(m.espn_slug&&LEAGUE_NAMES[m.espn_slug])return m.espn_slug;if(m.league&&LEAGUE_NAME_TO_SLUG[m.league])return LEAGUE_NAME_TO_SLUG[m.league];return m.league||'other';}
function leagueSlugFor(name){const s=String(name||'').toLowerCase().split('').map(ch=>/[\p{L}\p{N}_-]/u.test(ch)?ch:'-').join('').replace(/-{2,}/g,'-').replace(/^-+|-+$/g,'');return s||'x';}
function localDayStr(d){const x=new Date(d);if(isNaN(x))return '';return x.getFullYear()+'-'+String(x.getMonth()+1).padStart(2,'0')+'-'+String(x.getDate()).padStart(2,'0');}
function matchSort(a,b){const la=isLiveMatch(a)?0:1,lb=isLiveMatch(b)?0:1;if(la!==lb)return la-lb;const ka=String(a.kickoff||''),kb=String(b.kickoff||'');if(ka!==kb)return ka<kb?-1:1;return String(a.id).localeCompare(String(b.id));}
function filterMatches(items,filter,todayStr){if(filter==='live')return items.filter(isLiveMatch);if(filter==='results')return items.filter(isFinishedMatch);if(filter==='today')return items.filter(m=>localDayStr(m.kickoff)===todayStr);if(filter==='upcoming')return items.filter(m=>!isLiveMatch(m)&&!isFinishedMatch(m));return items.slice();}
function groupMatches(items,lang){const groups=new Map();for(const m of items){const k=leagueKeyOf(m);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(m);}const prio=lang==='ar'?LEAGUE_PRIORITY_AR:LEAGUE_PRIORITY_DEFAULT;const rank=k=>{const i=prio.indexOf(k);return i<0?prio.length:i;};const arr=[...groups.entries()].map(([key,list])=>({key,items:list.slice().sort(matchSort),live:list.some(isLiveMatch)}));arr.sort((a,b)=>((b.live?1:0)-(a.live?1:0))||(rank(a.key)-rank(b.key))||String(a.key).localeCompare(String(b.key)));return arr;}
/*__/PURE__*/
const tr=(key)=>t(key);
function t(key){const d=dict[currentLang]||dict.en;const v=d[key];if(v!=null)return v;const e=dict.en[key];return e!=null?e:key;}
function teamName(name){if(currentLang==='ar'&&teamsAr&&name&&teamsAr[name])return teamsAr[name];return name||'';}
function leagueName(m){const key=m?leagueKeyOf(m):null;const e=key&&LEAGUE_NAMES[key];if(e)return currentLang==='ar'?(e.ar||e.en):e.en;return (m&&m.league)||'';}
function countryName(m){if(currentLang==='ar'&&m&&m.country)return COUNTRY_AR[m.country]||m.country;return (m&&m.country)||'';}
function ensureTeamsAr(){if(currentLang!=='ar'||teamsAr||teamsArPending)return;teamsArPending=fetch('/teams-ar.json').then(r=>r.ok?r.json():null).then(d=>{if(d&&typeof d==='object'){teamsAr=d;if(feedData)renderFeed();}}).catch(()=>{});}
function rerenderDynamic(){if(feedData)renderFeed();if(lastCalendarData)renderCalendar(lastCalendarData);if(lastNewsData)renderNews(lastNewsData);}

const select=document.querySelector('#language');langs.forEach(l=>{let o=document.createElement('option');o.value=l;o.textContent=names[l];select.append(o)});
function setLang(l){if(!langs.includes(l))l='en';currentLang=l;localStorage.setItem('kooora-lang',l);select.value=l;document.documentElement.lang=l;document.documentElement.dir=l==='ar'?'rtl':'ltr';const d=dict[l]||dict.en;document.querySelectorAll('[data-i]').forEach(e=>{const v=d[e.dataset.i]??dict.en[e.dataset.i];if(v!=null)e.innerHTML=v;});ensureTeamsAr();rerenderDynamic();}
const saved=localStorage.getItem('kooora-lang');const detected=navigator.languages?.map(x=>x.toLowerCase()).find(x=>langs.some(l=>x===l.toLowerCase()||x.startsWith(l.toLowerCase()+'-')));setLang(saved||detected||'en');select.addEventListener('change',()=>setLang(select.value));
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function label(s){const key=STATUS_LABEL_KEY[String(s||'').toUpperCase()];return key?t(key):(s||'');}
function statusClass(m){const s=String(m.status||'').toLowerCase().replace(/[^a-z0-9]+/g,'-');const live=['1h','2h','ht','et','live'].includes(s)?' is-live':'';return 'st-'+s+live+(m.demo?' is-demo':'');}
function logoImg(src,name){return src?`<img class="team-logo" src="${esc(src)}" alt="" width="26" height="26" loading="lazy" decoding="async" onerror="this.remove()">`:`<span class="team-logo team-logo-fallback" aria-hidden="true">${esc(String(name||'?').slice(0,1))}</span>`;}
function rowHtml(m,locale){const live=isLiveMatch(m);const fin=isFinishedMatch(m);const centre=live?`<b class="row-score">${m.home_score??'–'} - ${m.away_score??'–'}</b><span class="row-minute">${m.minute!=null?esc(m.minute)+"&prime;":esc(label(m.status))}</span>`:fin?`<b class="row-score">${m.home_score??'–'} - ${m.away_score??'–'}</b><span class="row-minute">${esc(label(m.status))}</span>`:`<b class="row-time">${new Date(m.kickoff).toLocaleTimeString(locale,{hour:'2-digit',minute:'2-digit'})}</b><span class="row-minute">${esc(label(m.status))}</span>`;return `<article class="match-row ${statusClass(m)}"><button class="match-open" data-match-id="${esc(m.id)}" aria-label="${esc(teamName(m.home))} vs ${esc(teamName(m.away))} — ${t('matchCentreBtn')}"><span class="row-teams"><span class="row-team">${logoImg(m.home_logo,m.home)}<span class="row-team-name team-link" data-team-hub="${esc('team:'+String(m.home||'').toLowerCase().replaceAll(' ','-'))}" title="صفحة النادي">${esc(teamName(m.home))}</span></span><span class="row-team">${logoImg(m.away_logo,m.away)}<span class="row-team-name team-link" data-team-hub="${esc('team:'+String(m.away||'').toLowerCase().replaceAll(' ','-'))}" title="صفحة النادي">${esc(teamName(m.away))}</span></span></span><span class="row-centre">${centre}</span></button><span class="row-meta"><span class="status ${statusClass(m)}">${esc(label(m.status))}${m.demo?' · '+t('demoBadge'):''}</span></span></article>`;}
function liveStripHtml(items,locale){if(!items.length)return '';return `<section class="live-strip" aria-label="${esc(t('liveNow'))}"><div class="live-strip-head"><span class="live-dot" aria-hidden="true"></span><h3>${esc(t('liveNow'))}</h3><span class="live-count">${items.length}</span></div><div class="live-strip-scroll">${items.map(m=>`<button class="live-chip" data-match-id="${esc(m.id)}"><span class="live-chip-teams">${esc(teamName(m.home))} <b>${m.home_score??'–'}–${m.away_score??'–'}</b> ${esc(teamName(m.away))}</span><span class="live-chip-meta">${m.minute!=null?esc(m.minute)+"&prime;":esc(label(m.status))} · ${esc(leagueName(m))}</span></button>`).join('')}</div></section>`;}
const GROUP_CHUNK=3;
let renderedGroups=[],renderedGroupCount=0,groupObserver=null;
function groupHtml(g,locale){const collapsed=collapsedLeagues.has(g.key);const slug=leagueSlugFor(leagueName({espn_slug:g.key,league:g.items[0]&&g.items[0].league}));return `<section class="league-group${collapsed?' is-collapsed':''}" data-group="${esc(g.key)}"><header class="league-head"><button class="league-toggle" data-collapse="${esc(g.key)}" aria-expanded="${collapsed?'false':'true'}" aria-label="${esc(collapsed?t('expandWord'):t('collapseWord'))}"><span class="league-name">${esc(leagueName(g.items[0]))}</span>${g.live?'<span class="live-dot" aria-hidden="true"></span>':''}<span class="league-count">${g.items.length}</span><span class="league-chev" aria-hidden="true">${collapsed?'▸':'▾'}</span></button><a class="league-link" href="/league/${esc(slug)}" aria-label="${esc(t('leaguePageWord'))}">↗</a></header><div class="league-rows">${g.items.map(m=>rowHtml(m,locale)).join('')}</div></section>`;}
function renderLeagueList(groups){const el=document.querySelector('#league-list');if(!el)return;el.innerHTML=groups.map(g=>{const m=g.items[0];const slug=leagueSlugFor(leagueName(m));return `<li><a href="/league/${esc(slug)}"><strong>${esc(leagueName(m))}</strong><span>${esc(countryName(m))} · ${g.items.length}</span></a></li>`;}).join('');}
function renderFeed(){const cards=document.querySelector('#cards');if(!cards||!feedData)return;const locale=currentLang==='ar'?'ar':(document.documentElement.lang||'en');const items=Array.isArray(feedData.items)?feedData.items:[];const today=localDayStr(new Date());const counts={all:items.length,live:items.filter(isLiveMatch).length,today:items.filter(m=>localDayStr(m.kickoff)===today).length,upcoming:items.filter(m=>!isLiveMatch(m)&&!isFinishedMatch(m)).length,results:items.filter(isFinishedMatch).length};document.querySelectorAll('#feed-tabs [data-count]').forEach(el=>{el.textContent=counts[el.dataset.count]??'';});document.querySelectorAll('#feed-tabs .feed-tab').forEach(b=>{const on=b.dataset.filter===feedFilter;b.classList.toggle('is-active',on);b.setAttribute('aria-selected',on?'true':'false');});const filtered=filterMatches(items,feedFilter,today);const stateEl=document.querySelector('#state');if(stateEl){stateEl.textContent=`${filtered.length} ${t('matchesWord')}${feedFilter!=='all'?' / '+items.length:''} · ${t('sourceWord')}: ${feedData.source||''}${feedData.stale?' · '+t('staleWord'):''}`;stateEl.classList.toggle('is-stale',!!feedData.stale);}const liveItems=items.filter(isLiveMatch);renderedGroups=groupMatches(filtered,currentLang);renderedGroupCount=0;if(groupObserver){groupObserver.disconnect();groupObserver=null;}if(!items.length){cards.innerHTML=`<p class="feed-empty">${esc(t('noMatches'))}</p>`;}
 else if(!filtered.length){cards.innerHTML=(feedFilter==='all'?liveStripHtml(liveItems,locale):'')+`<p class="feed-empty">${esc(t('noMatchesFilter'))}</p>`;}
 else{cards.innerHTML=(feedFilter==='all'?liveStripHtml(liveItems,locale):'')+'<div id="feed-groups"></div><div id="feed-sentinel" aria-hidden="true"></div>';showMoreGroups(true);observeSentinel();}
 renderLeagueList(groupMatches(items,currentLang));updateMoreButton();}
function showMoreGroups(reset){const host=document.querySelector('#feed-groups');if(!host)return;const locale=currentLang==='ar'?'ar':(document.documentElement.lang||'en');const end=Math.min(renderedGroups.length,renderedGroupCount+GROUP_CHUNK);const slice=renderedGroups.slice(renderedGroupCount,end);if(slice.length)host.insertAdjacentHTML('beforeend',slice.map(g=>groupHtml(g,locale)).join(''));renderedGroupCount=end;}
function observeSentinel(){const s=document.querySelector('#feed-sentinel');if(!s)return;if(!('IntersectionObserver' in window)){while(renderedGroupCount<renderedGroups.length)showMoreGroups();return;}groupObserver=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){showMoreGroups();if(renderedGroupCount>=renderedGroups.length&&groupObserver){groupObserver.disconnect();groupObserver=null;}}},{rootMargin:'600px 0px'});groupObserver.observe(s);}
function updateMoreButton(){const btn=document.querySelector('#feed-more');if(!btn||!feedData)return;const total=feedData.pagination&&feedData.pagination.total;const loaded=(feedData.items||[]).length;btn.hidden=!(total&&loaded<total)||feedMoreBusy;btn.textContent=feedMoreBusy?t('loadingMore'):t('loadMore');}
async function loadMoreMatches(){if(feedMoreBusy||!feedData)return;const total=feedData.pagination&&feedData.pagination.total;if(!total||feedData.items.length>=total)return;feedMoreBusy=true;updateMoreButton();try{const next=feedPage+1;const r=await fetch(`/api/matches?limit=${FEED_PAGE_SIZE}&page=${next}`,{cache:'no-store'});if(!r.ok)throw Error('API '+r.status);const data=await r.json();const seen=new Set(feedData.items.map(m=>m.id));for(const m of data.items||[])if(!seen.has(m.id)){feedData.items.push(m);seen.add(m.id);}feedData.pagination=data.pagination;feedPage=next;feedMoreBusy=false;renderFeed();}catch(_){feedMoreBusy=false;updateMoreButton();}}
function feedSetData(data){feedData=data;renderFeed();}
function feedSkeletonHtml(){return '<div class="skeleton-groups" aria-hidden="true">'+('<section class="league-group skeleton-group"><div class="skel-line w40"></div><div class="skel-line w80"></div><div class="skel-line w60"></div></section>').repeat(3)+'</div>';}
/* Phase 6: shared freshness + error/skeleton helpers. Every data section
   surfaces the API envelope's updated_at/stale pair the same way, and
   every failure renders the same friendly error block with a retry
   button wired through the retryActions registry below. */
function freshnessHtml(data){if(!data||(data.updated_at==null&&!data.stale))return '';const when=data.updated_at?new Date(data.updated_at*1000).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'}):'';const stale=!!data.stale;return `<span class="freshness${stale?' is-stale':''}" role="status">${stale?'⚠ ':''}${esc(t('updatedWord'))}${when?' · '+esc(when):''}${stale?' · '+esc(t('staleWord')):''}</span>`;}
function errorStateHtml(message,retryKey){return `<div class="error-state" role="alert"><p>${esc(t('loadErrorWord'))}${message?` <small>${esc(message)}</small>`:''}</p>${retryKey?`<button type="button" class="retry-btn" data-retry="${esc(retryKey)}">${esc(t('retryWord'))}</button>`:''}</div>`;}
function linesSkeletonHtml(n){return '<div class="skeleton-lines" aria-hidden="true">'+('<div class="skel-line w80"></div><div class="skel-line w60"></div><div class="skel-line w40"></div>').repeat(n||1)+'</div>';}
const retryActions={};
document.addEventListener('click',event=>{const b=event.target.closest('[data-retry]');if(!b)return;const fn=retryActions[b.dataset.retry];if(fn){event.preventDefault();fn();}});
const MATCH_CACHE_KEY='kooora-public-matches-v1';
const MATCH_CACHE_MAX_AGE=5*60*1000;
let matchLoadInFlight=null,lastMatchFetchAt=0;
function readMatchCache(){
 try{const cached=JSON.parse(localStorage.getItem(MATCH_CACHE_KEY)||'null');if(cached&&cached.data&&Array.isArray(cached.data.items))return cached;}catch(_error){}
 return null;
}
function writeMatchCache(data){
 try{localStorage.setItem(MATCH_CACHE_KEY,JSON.stringify({saved_at:Date.now(),data}));}catch(_error){}
}
const FEED_PAGE_SIZE=50;
async function load(options={}){
 if(matchLoadInFlight)return matchLoadInFlight;
 const state=document.querySelector('#state'),cached=readMatchCache();
 if(cached&&!options.force&&Date.now()-cached.saved_at<=MATCH_CACHE_MAX_AGE){feedSetData(cached.data);state.textContent+=' · '+t('cachedWord');}
 else if(!cached){state.textContent=t('loadingMatches');const cardsEl=document.querySelector('#cards');if(cardsEl&&!cardsEl.children.length)cardsEl.innerHTML=feedSkeletonHtml();}
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),9000);
 matchLoadInFlight=(async()=>{
  try{
   const response=await fetch(`/api/matches?limit=${FEED_PAGE_SIZE}&page=1`,{signal:controller.signal,cache:'no-store'});
   if(!response.ok)throw Error('API '+response.status);
   const data=await response.json();
   if(!Array.isArray(data.items))throw Error('Invalid match response');
   const prevItems=(feedData&&feedData.items)||[];
   if(prevItems.length>data.items.length){const seen=new Set(data.items.map(m=>m.id));for(const m of prevItems)if(!seen.has(m.id)){data.items.push(m);seen.add(m.id);}data.pagination={...(data.pagination||{}),total:(data.pagination&&data.pagination.total)||data.items.length};}
   else feedPage=1;
   feedSetData(data);writeMatchCache(data);lastMatchFetchAt=Date.now();
  }catch(error){
   if(cached){feedSetData(cached.data);const age=Math.max(0,Math.round((Date.now()-cached.saved_at)/60000));state.textContent=`${t('showingSaved')} · ${age} ${t('minOld')} · ${navigator.onLine?t('refreshFailed'):t('offlineWord')}`;}
   else{state.textContent=t('unableLoad')+': '+(error.name==='AbortError'?t('timedOut'):error.message);const cardsEl=document.querySelector('#cards');if(cardsEl&&cardsEl.querySelector('.skeleton-groups'))cardsEl.innerHTML='';}
  }finally{clearTimeout(timeout);matchLoadInFlight=null;}
 })();
 return matchLoadInFlight;
}
document.querySelector('#refresh').addEventListener('click',()=>load({force:true}));
document.querySelectorAll('#feed-tabs .feed-tab').forEach(b=>b.addEventListener('click',()=>{if(feedFilter!==b.dataset.filter){feedFilter=b.dataset.filter;renderFeed();}}));
const feedMoreBtn=document.querySelector('#feed-more');if(feedMoreBtn)feedMoreBtn.addEventListener('click',loadMoreMatches);
document.querySelector('#cards').addEventListener('click',event=>{const toggle=event.target.closest('[data-collapse]');if(!toggle)return;const key=toggle.dataset.collapse;if(collapsedLeagues.has(key))collapsedLeagues.delete(key);else collapsedLeagues.add(key);const group=toggle.closest('.league-group');if(group){const collapsed=collapsedLeagues.has(key);group.classList.toggle('is-collapsed',collapsed);toggle.setAttribute('aria-expanded',collapsed?'false':'true');toggle.setAttribute('aria-label',collapsed?t('expandWord'):t('collapseWord'));const chev=toggle.querySelector('.league-chev');if(chev)chev.textContent=collapsed?'▸':'▾';}});
document.querySelector('#year').textContent=new Date().getFullYear();
load();
let backgroundRefreshTimer=null;
function refreshInterval(){
 const saver=localStorage.getItem('kooora-data-saver')==='1'||navigator.connection?.saveData;
 return saver?120000:30000;
}
function scheduleMatchRefresh(){
 if(backgroundRefreshTimer)clearInterval(backgroundRefreshTimer);
 backgroundRefreshTimer=setInterval(()=>{
  if(document.visibilityState==='visible'&&navigator.onLine&&Date.now()-lastMatchFetchAt>=refreshInterval())load({force:true});
 },refreshInterval());
}
scheduleMatchRefresh();
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible'&&navigator.onLine&&Date.now()-lastMatchFetchAt>refreshInterval())load({force:true});});
window.addEventListener('online',()=>load({force:true}));
window.addEventListener('storage',event=>{if(event.key==='kooora-data-saver')scheduleMatchRefresh();});
const matchDetail=document.querySelector('#match-detail');
let lastMatchId='';
retryActions.match=()=>{if(!lastMatchId)return;const btn=document.querySelector(`#cards [data-match-id="${CSS.escape(lastMatchId)}"]`);if(btn)btn.click();};
document.querySelector('#cards').addEventListener('click',async event=>{const button=event.target.closest('[data-match-id]');if(!button)return;const id=button.dataset.matchId;lastMatchId=id;matchDetail.hidden=false;matchDetail.innerHTML=`<p class="state">${esc(t('mdLoading'))}</p>`+linesSkeletonHtml(2);try{const [matchResponse,h2hResponse,centerResponse]=await Promise.all([fetch('/api/matches/'+encodeURIComponent(id)),fetch('/api/matches/'+encodeURIComponent(id)+'/h2h'),fetch('/api/matches/'+encodeURIComponent(id)+'/center')]);const [matchData,h2h,center]=await Promise.all([matchResponse.json(),h2hResponse.json(),centerResponse.json()]);if(!matchResponse.ok||!h2hResponse.ok||!centerResponse.ok)throw Error(matchData.error||h2h.error||center.error||'Match centre unavailable');const m=matchData.item;const timeline=center.timeline||m.events||[];matchDetail.innerHTML=`<div class="match-detail-head"><div><div class="eyebrow">${esc(t('mdTitle'))}${m.demo?' · '+esc(t('demoBadge')):''}</div><h3>${m.home_logo?`<img class="team-logo" src="${esc(m.home_logo)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:''}${esc(teamName(m.home))} <b>${m.home_score??'–'} : ${m.away_score??'–'}</b> ${esc(teamName(m.away))}${m.away_logo?`<img class="team-logo" src="${esc(m.away_logo)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:''}</h3><small>${esc(leagueName(m))} · ${esc(label(m.status))} · ${esc(m.kickoff||'')}${center.venue?` · ${esc(center.venue.name||'')}`:''}</small></div><button type="button" id="match-detail-close">${esc(t('close'))}</button></div><div class="match-detail-grid"><section><h4>${esc(t('eventsTitle'))}</h4>${timeline.length?timeline.map(e=>`<div class="match-event"><b>${e.minute==null?'—':esc(e.minute)+"′"}</b><span>${esc(e.type)} · ${esc(e.player||'')}${e.assist?` · ${esc(t('assistWord'))}: ${esc(e.assist)}`:''}</span><small>${esc(teamName(e.team||''))}</small></div>`).join(''):`<p>${esc(t('noEvents'))}</p>`}</section><section><h4>${esc(t('h2hTitle'))}</h4><p class="h2h-score"><b>${esc(h2h.summary.home_team_wins)}</b> ${esc(t('winsWord'))} · <b>${esc(h2h.summary.draws)}</b> ${esc(t('drawsWord'))} · <b>${esc(h2h.summary.away_team_wins)}</b> ${esc(t('winsWord'))}</p><small>${esc(t('h2hSample').replace('{a}',esc(h2h.completed_matches)).replace('{b}',esc(h2h.sample_size)))}</small>${h2h.recent.length?h2h.recent.map(x=>`<div class="match-event"><span>${esc(teamName(x.home))} <b>${x.home_score??'–'} : ${x.away_score??'–'}</b> ${esc(teamName(x.away))}</span><small>${esc(x.kickoff||'')} · ${esc(label(x.status))}</small></div>`).join(''):`<p>${esc(t('noH2H'))}</p>`}<small>${esc(h2h.note)}</small></section></div><div class="match-detail-grid"><section><h4>${esc(t('lineupsTitle'))}</h4>${center.lineups?.length?center.lineups.map(x=>`<div class="detail-source"><b>${esc(teamName(x.team))}</b> · ${esc(x.formation||t('formationNA'))} · ${esc(x.source)}<div>${(x.players||[]).map(p=>`<button type="button" class="player-link" data-player-link data-player="${esc(p.name||'')}" data-team="${esc(x.team||'')}">${esc(p.number??'')} ${esc(p.name||t('unknownName'))}</button> (${esc(p.position||p.role||'—')})`).join(' · ')||esc(t('noPlayers'))}</div></div>`).join(''):`<p>${esc(t('noLineups'))}</p>`}</section><section><h4>${esc(t('statsTitle'))}</h4>${center.statistics?.length?center.statistics.map(x=>`<div class="detail-source"><b>${esc(teamName(x.team))}</b> · ${esc(x.source)}<div>${(x.statistics||[]).map(v=>`${esc(v.type)}: ${esc(v.value)}`).join(' · ')||esc(t('noStatsSupplied'))}</div></div>`).join(''):`<p>${esc(t('noTeamStats'))}</p>`}</section><section><h4>${esc(t('shotMapTitle'))}</h4>${center.shot_map?.length?center.shot_map.map(x=>`<div class="match-event">${esc(x.minute??'—')}′ · ${esc(x.player||t('unknownName'))} · ${esc(x.outcome)} · (${esc(x.x)}, ${esc(x.y)})</div>`).join(''):`<p>${esc(t('noShots'))}</p>`}</section><section><h4>${esc(t('ratingsTitle'))}</h4>${center.player_ratings?.length?center.player_ratings.map(x=>`<div class="match-event">${esc(x.player||x.name||t('playerFallback'))} · ${esc(x.rating)} <small>${esc(x.source)}</small></div>`).join(''):`<p>${esc(t('noRatings'))}</p>`}</section></div><small>${esc(center.note)}</small>`;loadMatchAnalytics(id);}catch(error){matchDetail.innerHTML=errorStateHtml(error.message,'match');}});
matchDetail.addEventListener('click',event=>{if(event.target.id==='match-detail-close')matchDetail.hidden=true;});
const calendarForm=document.querySelector('#calendar-form'),calendarFrom=document.querySelector('#calendar-from'),calendarTo=document.querySelector('#calendar-to');
const localToday=new Date(),localDate=new Date(localToday.getTime()-localToday.getTimezoneOffset()*60000).toISOString().slice(0,10);calendarFrom.value=localDate;calendarTo.value=localDate;
calendarForm.addEventListener('submit',async event=>{event.preventDefault();const target=document.querySelector('#calendar-results');target.innerHTML=`<p class="state">${esc(t('calLoading'))}</p>`+linesSkeletonHtml(1);try{const query=new URLSearchParams(new FormData(calendarForm));const data=await(await fetch('/api/calendar?'+query)).json();if(!data.ok)throw Error(data.error||'Calendar unavailable');lastCalendarData=data;renderCalendar(data);}catch(error){target.innerHTML=errorStateHtml(t('calError')+' '+error.message,'calendar');}});
retryActions.calendar=()=>calendarForm.requestSubmit();
function renderCalendar(data){const target=document.querySelector('#calendar-results');if(!target)return;const items=data.items||[];target.innerHTML=items.length?items.map(m=>`<article class="card compact"><div><strong>${esc(teamName(m.home))}</strong> vs <strong>${esc(teamName(m.away))}</strong><p>${esc(leagueName(m))} · ${new Date(m.kickoff).toLocaleString(document.documentElement.lang)}</p></div><span class="status ${statusClass(m)}">${esc(label(m.status))}</span></article>`).join(''):`<p>${esc(t('calEmpty'))}</p>`;}
// Server-Sent Events provide push updates with automatic browser reconnection.
if('EventSource' in window){const stream=new EventSource('/api/stream');stream.addEventListener('matches',e=>{try{feedSetData(JSON.parse(e.data));}catch(_){}});stream.onerror=()=>{document.querySelector('#state').textContent=t('streamInterrupted');};}
let adminToken=sessionStorage.getItem('kooora-admin-token')||'';const login=document.querySelector('#login-form'),workspace=document.querySelector('#admin-workspace'),loginBox=document.querySelector('#admin-login');
async function adminFetch(path,opts={}){return fetch(path,{...opts,headers:{'Content-Type':'application/json','Authorization':'Bearer '+adminToken,...opts.headers}});}
async function loadCommunityReports(){
 const root=document.querySelector('#community-report-list');if(!root)return;root.textContent='Loading reports…';
 try{const r=await adminFetch('/api/admin/community/reports?status=pending');const d=await r.json();if(!r.ok)throw Error(d.error||'Could not load reports');root.innerHTML=d.items.length?d.items.map(x=>`<article class="community-card"><strong>${esc(x.target_type)} · ${esc(x.reason)}</strong><p>${esc(x.details||'No extra details')}</p><small>Reported by @${esc(x.reporter)} · ${new Date(x.created_at*1000).toLocaleString()}</small><div class="community-actions"><button type="button" data-mod-action="hide" data-mod-type="${esc(x.target_type)}" data-mod-id="${esc(x.target_id)}">Hide content</button><button type="button" data-mod-action="dismiss_report" data-mod-type="report" data-mod-id="${esc(x.id)}">Dismiss</button>${x.target_type==='user'?`<button type="button" data-mod-action="suspend_user" data-mod-type="user" data-mod-id="${esc(x.target_id)}">Suspend user</button>`:''}</div></article>`).join(''):'<p>No pending reports.</p>';}catch(e){root.textContent=e.message;}
}
// Phase 10 newsroom: editorial workflow over generated match reports.
let currentReportId='';
async function loadReports(){
 const root=document.querySelector('#report-list');if(!root)return;root.textContent='Loading reports…';
 try{const status=document.querySelector('#report-status').value;const r=await adminFetch('/api/admin/reports?status='+encodeURIComponent(status));const d=await r.json();if(!r.ok)throw Error(d.error||'Could not load reports');root.innerHTML=d.items.length?d.items.map(x=>`<article class="community-card"><strong>${esc(x.headline)}</strong><p><small>${esc(x.league||'')} · ${esc(x.match_id)} · الحالة: ${esc(x.status)} · التحقق الرقمي: ${x.verification_ok?'✅ ناجح':'❌ فاشل'+(x.verification_failures&&x.verification_failures.length?' ('+x.verification_failures.join(', ')+')':'')}</small></p><div class="community-actions"><button type="button" data-report-open="${esc(x.id)}">فتح في المحرر</button>${x.status==='published'?`<a href="/report/${esc(x.id)}" target="_blank" rel="noopener">عرض الصفحة المنشورة</a>`:''}</div></article>`).join(''):'<p>No reports in this state yet. Generate drafts for a date above.</p>';}catch(e){root.textContent=e.message;}
}
async function openReport(id){
 currentReportId=id;const editor=document.querySelector('#report-editor');editor.hidden=false;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(id));const d=await r.json();if(!r.ok)throw Error(d.error||'Could not load report');const item=d.item;document.querySelector('#report-editor-title').textContent='Report · '+item.match_id+' · '+item.status;document.querySelector('#report-headline').value=item.headline;document.querySelector('#report-body').value=item.body;document.querySelector('#report-facts').textContent=JSON.stringify(item.facts,null,1);const v=item.verification||{};document.querySelector('#report-verification').textContent=v.ok?`✅ التحقق الرقمي ناجح — ${v.checked} رقماً كلها من بيانات المصدر المخزّنة.`:`❌ التحقق الرقمي فاشل — أرقام لا أثر لها في المصدر: ${(v.failures||[]).join(', ')||'غير معروفة'}. لا يمكن النشر قبل الإصلاح.`;}catch(e){document.querySelector('#report-verification').textContent=e.message;}
}
document.querySelector('#report-refresh')?.addEventListener('click',loadReports);
document.querySelector('#report-list')?.addEventListener('click',event=>{const b=event.target.closest('[data-report-open]');if(b)openReport(b.dataset.reportOpen);});
document.querySelector('#report-generate')?.addEventListener('click',async()=>{
 const date=document.querySelector('#report-date').value;const state=document.querySelector('#admin-state');
 if(!date){state.textContent='Choose a date to generate drafts.';return;}
 try{const r=await adminFetch('/api/admin/reports/generate',{method:'POST',body:JSON.stringify({date})});const d=await r.json();if(!r.ok)throw Error(d.error||'Generation failed');state.textContent=`Generation for ${date}: ${d.created} created, ${d.existing} existing, ${d.skipped} skipped.`;document.querySelector('#report-status').value='draft';await loadReports();}catch(e){state.textContent=e.message;}
});
document.querySelector('#report-save')?.addEventListener('click',async()=>{
 if(!currentReportId)return;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(currentReportId)+'/edit',{method:'POST',body:JSON.stringify({headline:document.querySelector('#report-headline').value,body:document.querySelector('#report-body').value})});const d=await r.json();if(!r.ok)throw Error(d.error||'Save failed');await openReport(currentReportId);await loadReports();}catch(e){document.querySelector('#report-verification').textContent=e.message;}
});
document.querySelector('#report-publish')?.addEventListener('click',async()=>{
 if(!currentReportId)return;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(currentReportId)+'/publish',{method:'POST',body:'{}'});const d=await r.json();if(!r.ok)throw Error(d.detail||d.error||'Publish failed');await openReport(currentReportId);await loadReports();}catch(e){document.querySelector('#report-verification').textContent=e.message;}
});
document.querySelector('#report-archive')?.addEventListener('click',async()=>{
 if(!currentReportId)return;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(currentReportId)+'/archive',{method:'POST',body:'{}'});const d=await r.json();if(!r.ok)throw Error(d.error||'Archive failed');await openReport(currentReportId);await loadReports();}catch(e){document.querySelector('#report-verification').textContent=e.message;}
});
document.querySelector('#community-reports-refresh')?.addEventListener('click',loadCommunityReports);
document.querySelector('#community-report-list')?.addEventListener('click',async event=>{
 const button=event.target.closest('[data-mod-action]');if(!button)return;
 try{const r=await adminFetch('/api/admin/community/moderate',{method:'POST',body:JSON.stringify({action:button.dataset.modAction,target_type:button.dataset.modType,target_id:button.dataset.modId,reason:'Reviewed from moderation queue'})});const d=await r.json();if(!r.ok)throw Error(d.error||'Moderation action failed');await loadCommunityReports();}catch(e){document.querySelector('#admin-state').textContent=e.message;}
});
async function showAdmin(){if(!adminToken)return;const [r,meResponse]=await Promise.all([adminFetch('/api/admin/summary'),adminFetch('/api/admin/me')]);if(!r.ok||!meResponse.ok){adminToken='';sessionStorage.removeItem('kooora-admin-token');return;}const [s,me]=await Promise.all([r.json(),meResponse.json()]);loginBox.hidden=true;workspace.hidden=false;document.querySelector('#admin-identity').textContent=`Signed in: ${me.username} · Role: ${me.role}`;document.querySelector('#match-form').hidden=!['admin','editor'].includes(me.role);const bf=document.querySelector('#broadcast-form'),bof=document.querySelector('#broadcast-override-form');if(bf)bf.hidden=!['admin','editor'].includes(me.role);if(bof)bof.hidden=!['admin','editor'].includes(me.role);document.querySelector('.identity-review').hidden=!['admin','reviewer'].includes(me.role);document.querySelector('.community-moderation').hidden=!['admin','reviewer'].includes(me.role);if(['admin','reviewer'].includes(me.role))await loadCommunityReports();const edPanel=document.querySelector('.editorial-panel');if(edPanel){edPanel.hidden=!['admin','editor'].includes(me.role);if(!edPanel.hidden)await loadReports();}document.querySelector('#admin-stats').innerHTML=Object.entries(s).map(([k,v])=>`<span>${esc(k)}: ${v}</span>`).join('');await loadIntegrationOps();await loadPlatformHealth();}
login.addEventListener('submit',async e=>{e.preventDefault();const state=document.querySelector('#admin-state');try{const r=await fetch('/api/admin/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:document.querySelector('#admin-user').value,password:document.querySelector('#admin-pass').value})});const d=await r.json();if(!r.ok)throw Error(d.error||'Login failed');adminToken=d.token;sessionStorage.setItem('kooora-admin-token',adminToken);await showAdmin();}catch(err){state.textContent=err.message;}});
document.querySelector('#match-form').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.currentTarget),m=Object.fromEntries(f.entries());m.kickoff=new Date(m.kickoff).toISOString();m.home_score=null;m.away_score=null;try{const r=await adminFetch('/api/admin/matches',{method:'POST',body:JSON.stringify(m)});const d=await r.json();if(!r.ok)throw Error(d.error);document.querySelector('#admin-state').textContent='Match saved as DEMO data.';e.currentTarget.reset();load();}catch(err){document.querySelector('#admin-state').textContent=err.message;}});

const reviewList=document.querySelector('#identity-review-list');
async function loadIdentityReview(){if(!reviewList)return;reviewList.textContent='Loading pending identities…';try{const source=document.querySelector('#review-source').value,type=document.querySelector('#review-type').value;const [pending,entities]=await Promise.all([adminFetch(`/api/admin/integration/identity-review?source=${encodeURIComponent(source)}&entity_type=${encodeURIComponent(type)}`),adminFetch(`/api/admin/integration/entities?entity_type=${encodeURIComponent(type)}`)]);const pd=await pending.json(),ed=await entities.json();if(!pending.ok||!entities.ok)throw Error(pd.error||ed.error||'Unable to load identity review');if(!pd.items.length){reviewList.textContent='No pending records for this source and type.';return;}reviewList.innerHTML=pd.items.map((item,index)=>`<article class="review-item" data-index="${index}"><strong>${esc(item.payload?.name||item.source_entity_name||item.external_id)}</strong><small>${esc(item.source)} · ${esc(item.entity_type)} · External ID: ${esc(item.external_id)}</small><div class="review-actions"><button type="button" data-suggest="${index}">Find suggestions</button><select data-candidate="${index}" aria-label="Canonical identity"><option value="">Choose canonical entity</option>${ed.items.map(e=>`<option value="${esc(e.id)}">${esc(e.display_name)} · ${esc(e.id)}</option>`).join('')}</select><button type="button" data-link="${index}">Confirm link</button></div><div class="review-status" data-status="${index}"></div></article>`).join('');reviewList._pending=pd.items;}catch(error){reviewList.textContent=error.message;}}
document.querySelector('#review-load')?.addEventListener('click',loadIdentityReview);
reviewList?.addEventListener('click',async event=>{const suggest=event.target.closest('[data-suggest]'),link=event.target.closest('[data-link]');if(!suggest&&!link)return;const index=Number((suggest||link).dataset[suggest?'suggest':'link']),item=reviewList._pending?.[index];if(!item)return;const status=reviewList.querySelector(`[data-status="${index}"]`);try{if(suggest){const query=new URLSearchParams({source:item.source,entity_type:item.entity_type,external_id:item.external_id});const response=await adminFetch('/api/admin/integration/identity-suggestions?'+query);const data=await response.json();if(!response.ok)throw Error(data.error||'Suggestion request failed');const select=reviewList.querySelector(`[data-candidate="${index}"]`);for(const option of data.items){if(![...select.options].some(x=>x.value===option.canonical_entity_id)){const el=document.createElement('option');el.value=option.canonical_entity_id;el.textContent=`${option.display_name} · ${Math.round(option.score*100)}%`;select.append(el);}}status.textContent=data.items.length?`${data.items.length} suggestions loaded. Review carefully before confirming.`:'No close suggestions found; choose an entity manually if appropriate.';}else{const select=reviewList.querySelector(`[data-candidate="${index}"]`);if(!select.value)throw Error('Choose a canonical entity first.');const response=await adminFetch('/api/admin/integration/identity-review/link',{method:'POST',body:JSON.stringify({source:item.source,entity_type:item.entity_type,external_id:item.external_id,canonical_entity_id:select.value,confidence:1})});const data=await response.json();if(!response.ok)throw Error(data.error||'Link failed');status.textContent='Identity linked successfully.';setTimeout(loadIdentityReview,500);}}catch(error){status.textContent=error.message;}});
document.querySelector('#broadcast-form')?.addEventListener('submit',async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget).entries());try{const r=await adminFetch('/api/admin/broadcast/entry',{method:'POST',body:JSON.stringify(f)});const d=await r.json();if(!r.ok)throw Error(d.error);document.querySelector('#admin-state').textContent='Broadcast guide entry saved.';e.currentTarget.reset();loadBroadcastGuide();}catch(err){document.querySelector('#admin-state').textContent=err.message;}});
document.querySelector('#broadcast-override-form')?.addEventListener('submit',async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget).entries());try{const r=await adminFetch('/api/admin/broadcast/override',{method:'POST',body:JSON.stringify(f)});const d=await r.json();if(!r.ok)throw Error(d.error);document.querySelector('#admin-state').textContent='Broadcast match override saved.';e.currentTarget.reset();}catch(err){document.querySelector('#admin-state').textContent=err.message;}});
document.querySelector('#admin-logout').addEventListener('click',async()=>{await adminFetch('/api/admin/logout',{method:'POST',body:'{}'});adminToken='';sessionStorage.removeItem('kooora-admin-token');workspace.hidden=true;loginBox.hidden=false;});showAdmin();


// Authenticated operations dashboard: reports stored state only; it never implies live upstream reachability.
async function loadIntegrationOps(){
 const counts=document.querySelector('#integration-counts'),runs=document.querySelector('#sync-run-list');
 if(!counts||!runs)return;
 counts.textContent='Loading canonical integration metrics…';runs.textContent='Loading sync history…';
 try{
  const [summaryResponse,runsResponse]=await Promise.all([adminFetch('/api/admin/integration/summary'),adminFetch('/api/admin/integration/sync-runs')]);
  const [summary,runData]=await Promise.all([summaryResponse.json(),runsResponse.json()]);
  if(!summaryResponse.ok||!runsResponse.ok)throw Error(summary.error||runData.error||'Unable to load integration metrics');
  counts.innerHTML=Object.entries(summary.counts||{}).map(([key,value])=>`<span>${esc(key.replaceAll('_',' '))}: ${esc(value)}</span>`).join('')||'No canonical records yet.';
  const items=runData.items||[];
  runs.innerHTML=items.length?items.map(run=>`<article class="sync-run"><div><strong>${esc(run.source)} · ${esc(run.status)}</strong><small>Started: ${esc(new Date(run.started_at*1000).toLocaleString())}</small></div><div class="sync-metrics"><span>Fetched ${esc(run.fetched_count)}</span><span>Inserted ${esc(run.inserted_count)}</span><span>Updated ${esc(run.updated_count)}</span><span>Errors ${esc(run.error_count)}</span></div></article>`).join(''):'No synchronization runs have been recorded.';
 }catch(error){counts.textContent=error.message;runs.textContent='Sync history unavailable.';}
}
document.querySelector('#ops-refresh')?.addEventListener('click',loadIntegrationOps);

async function loadPlatformHealth(){
 const root=document.querySelector('#platform-health');if(!root)return;
 root.textContent='Checking runtime health…';
 try{
  const response=await adminFetch('/api/admin/monitoring');
  const data=await response.json();
  if(!response.ok)throw Error(data.error||'Health check failed');
  const rows=[
   ['Application database','SQLite (single-instance mode)'],
   ['Cache backend',data.cache?.backend||'unknown'],
   ['Admin sessions',data.sessions?.admin_backend||'unknown'],
   ['Fan sessions',data.sessions?.user_backend||'unknown'],
   ['PostgreSQL probe',data.postgres?.connected?'connected':'not connected'],
   ['Data provider',data.provider?.configured?'API key configured':'demo / no provider key'],
   ['HTTP requests',String(data.http?.http_requests ?? 0)],
   ['HTTP 5xx errors',String(data.http?.http_5xx ?? 0)],
   ...Object.entries(data.database?.counts||{}).map(([table,count])=>[`Records · ${table}`,String(count)])
  ];
  root.innerHTML=rows.map(([label,value])=>`<span><strong>${esc(label)}:</strong> ${esc(value)}</span>`).join('')+
   `<span><strong>Snapshot updated:</strong> ${esc(new Date().toLocaleTimeString())}</span>`;
 }catch(error){root.textContent=error.message;}
}
document.querySelector('#platform-health-refresh')?.addEventListener('click',loadPlatformHealth);

document.querySelector('#match-inspector-form')?.addEventListener('submit',async event=>{
 event.preventDefault();const target=document.querySelector('#match-inspector-result');target.textContent='Loading stored match details…';
 try{const fixtureId=document.querySelector('#inspect-fixture-id').value.trim();const response=await adminFetch('/api/admin/integration/match-details?fixture_id='+encodeURIComponent(fixtureId));const data=await response.json();if(!response.ok)throw Error(data.error||'Inspection failed');
  target.innerHTML=data.items.length?data.items.map(item=>`<article class="review-item"><strong>${esc(item.entity_type)} · ${esc(item.external_id)}</strong><small>${esc(item.source)} · ${esc(new Date(item.last_seen_at*1000).toLocaleString())}</small><pre>${esc(JSON.stringify(item.payload,null,2))}</pre></article>`).join(''):'No stored event, lineup or statistics records were found for this fixture ID.';
 }catch(error){target.textContent=error.message;}
});


// Fan accounts, followed teams and in-app notifications. These are persisted API records,
// not browser push notifications or proof of a live upstream event feed.
let fanToken=localStorage.getItem('kooora-fan-token')||sessionStorage.getItem('kooora-fan-token')||'';
const fanAuth=document.querySelector('#fan-auth'),fanWorkspace=document.querySelector('#fan-workspace');
async function fanFetch(path,opts={}){return fetch(path,{...opts,headers:{'Content-Type':'application/json','Authorization':'Bearer '+fanToken,...opts.headers}});}
function fanMessage(message){document.querySelector('#fan-state').textContent=message;}
async function loadFanWorkspace(){if(!fanToken)return;const meResponse=await fanFetch('/api/account/me');if(!meResponse.ok){fanToken='';sessionStorage.removeItem('kooora-fan-token');localStorage.removeItem('kooora-fan-token');return;}const me=await meResponse.json();fanAuth.hidden=true;fanWorkspace.hidden=false;document.querySelector('#fan-identity').textContent=`Signed in as ${me.username}`;
 const [teamsResponse,leaguesResponse,favoritesResponse,notificationsResponse,prefsResponse,personalResponse]=await Promise.all([fetch('/api/catalog/teams'),fetch('/api/catalog/leagues'),fanFetch('/api/favorites'),fanFetch('/api/notifications'),fanFetch('/api/notification-preferences'),fanFetch('/api/personalized/home')]);
 const [teams,leagues,favorites,notifications,prefs,personal]=await Promise.all([teamsResponse.json(),leaguesResponse.json(),favoritesResponse.json(),notificationsResponse.json(),prefsResponse.json(),personalResponse.json()]);
 const select=document.querySelector('#favorite-team');select.innerHTML='<option value="">Choose a team</option>'+teams.items.map(t=>`<option value="${esc(t.id)}">${esc(t.name)}</option>`).join('');
 const leagueSelect=document.querySelector('#favorite-league');leagueSelect.innerHTML='<option value="">Choose a competition</option>'+leagues.items.map(x=>`<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('');
 document.querySelector('#favorite-list').innerHTML=favorites.items.length?favorites.items.map(f=>{const entity=f.entity_type==='team'?teams.items.find(t=>t.id===f.entity_id):leagues.items.find(x=>x.id===f.entity_id);return `<article class="fan-item"><span>${esc(entity?.name||f.entity_id)} · ${esc(f.entity_type)}</span><button type="button" data-unfollow="${esc(f.entity_id)}" data-type="${esc(f.entity_type)}">Unfollow</button></article>`}).join(''):'No followed teams or competitions yet.';
 const personalized=document.querySelector('#personalized-matches');
 document.querySelector('#personalized-note').textContent=personal.personalized?'A feed built from the teams and competitions you follow.':'Follow teams to personalize this feed.';
 personalized.innerHTML=personal.items.length?personal.items.map(m=>`<article class="fan-item"><strong>${esc(teamName(m.home))} vs ${esc(teamName(m.away))}</strong><span>${esc(leagueName(m))}</span><small>${esc(m.kickoff||'')} · ${esc(label(m.status))}</small></article>`).join(''):'No matching fixtures in the currently stored catalogue.';
 document.querySelector('#fan-notifications').innerHTML=notifications.items.length?notifications.items.map(n=>`<article class="fan-item ${n.read_at?'':'unread'}"><strong>${esc(n.title)}</strong><span>${esc(n.body)}</span><small>${esc(new Date(n.created_at*1000).toLocaleString())}</small></article>`).join(''):'No notifications yet.';
 for(const [key,value] of Object.entries(prefs.preferences||{})){const input=document.querySelector(`.fan-preferences [name="${key}"]`);if(input)input.checked=!!value;}
}
async function fanAuthSubmit(event,path){event.preventDefault();const values=Object.fromEntries(new FormData(event.currentTarget).entries());try{const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});const data=await response.json();if(!response.ok)throw Error(data.error||'Account request failed');fanToken=data.token;localStorage.setItem('kooora-fan-token',fanToken);sessionStorage.setItem('kooora-fan-token',fanToken);fanMessage('');await loadFanWorkspace();}catch(error){fanMessage(error.message);}}
document.querySelector('#fan-register').addEventListener('submit',e=>fanAuthSubmit(e,'/api/auth/register'));
document.querySelector('#fan-login').addEventListener('submit',e=>fanAuthSubmit(e,'/api/auth/login'));
document.querySelector('#favorite-form').addEventListener('submit',async e=>{e.preventDefault();try{const response=await fanFetch('/api/favorites',{method:'POST',body:JSON.stringify({entity_type:'team',entity_id:document.querySelector('#favorite-team').value})});const data=await response.json();if(!response.ok)throw Error(data.error||'Unable to follow team');await loadFanWorkspace();}catch(error){fanMessage(error.message);}});
document.querySelector('#favorite-list').addEventListener('click',async e=>{const button=e.target.closest('[data-unfollow]');if(!button)return;await fanFetch('/api/favorites/remove',{method:'POST',body:JSON.stringify({entity_type:button.dataset.type,entity_id:button.dataset.unfollow})});await loadFanWorkspace();});
document.querySelector('#favorite-league-form').addEventListener('submit',async e=>{e.preventDefault();try{const response=await fanFetch('/api/favorites',{method:'POST',body:JSON.stringify({entity_type:'league',entity_id:document.querySelector('#favorite-league').value})});const data=await response.json();if(!response.ok)throw Error(data.error||'Unable to follow competition');await loadFanWorkspace();}catch(error){fanMessage(error.message);}});
document.querySelector('#save-fan-prefs').addEventListener('click',async()=>{const values={};document.querySelectorAll('.fan-preferences input[type="checkbox"]').forEach(input=>values[input.name]=input.checked);const response=await fanFetch('/api/notification-preferences',{method:'POST',body:JSON.stringify(values)});const data=await response.json();fanMessage(response.ok?'Notification preferences saved.':data.error||'Unable to save preferences.');});
document.querySelector('#read-all-notifications').addEventListener('click',async()=>{await fanFetch('/api/notifications/read',{method:'POST',body:JSON.stringify({ids:'all'})});await loadFanWorkspace();});
document.querySelector('#fan-logout').addEventListener('click',async()=>{await fanFetch('/api/auth/logout',{method:'POST',body:'{}'});fanToken='';sessionStorage.removeItem('kooora-fan-token');localStorage.removeItem('kooora-fan-token');fanWorkspace.hidden=true;fanAuth.hidden=false;});
loadFanWorkspace();

// Browser alerts are opt-in and are shown while the page is open.
// Background Web Push is prepared for service-worker delivery once VAPID sending is configured.
let knownFanNotificationIds=new Set();let fanNotificationsPrimed=false;
async function pollFanNotifications(){
 if(!fanToken||document.hidden)return;
 try{
  const response=await fanFetch('/api/notifications');if(!response.ok)return;
  const data=await response.json();
  if(!fanNotificationsPrimed){(data.items||[]).forEach(item=>knownFanNotificationIds.add(item.id));fanNotificationsPrimed=true;return;}
  for(const item of (data.items||[]).slice().reverse()){
   if(knownFanNotificationIds.has(item.id))continue;
   knownFanNotificationIds.add(item.id);
   if('Notification' in window&&Notification.permission==='granted'&&'serviceWorker' in navigator){
    const registration=await navigator.serviceWorker.ready;
    registration.showNotification(item.title,{body:item.body,tag:item.id,data:{match_id:item.match_id}});
   }
  }
  if(knownFanNotificationIds.size>500)knownFanNotificationIds=new Set([...knownFanNotificationIds].slice(-250));
 }catch(_error){}
}
if('serviceWorker' in navigator){navigator.serviceWorker.register('/service-worker.js').catch(()=>{});}
function decodeVapidKey(value){
 const padding='='.repeat((4-value.length%4)%4);
 const base64=(value+padding).replace(/-/g,'+').replace(/_/g,'/');
 const raw=atob(base64);return Uint8Array.from([...raw].map(ch=>ch.charCodeAt(0)));
}
document.querySelector('#enable-browser-notifications').addEventListener('click',async()=>{
 if(!('Notification' in window)){fanMessage(t('notifUnsupported'));return;}
 const permission=await Notification.requestPermission();
 if(permission!=='granted'){fanMessage(t('notifDenied'));return;}
 try{
  const config=await fetch('/api/push/config').then(r=>r.json());
  if(config.vapid_configured&&'serviceWorker' in navigator&&'PushManager' in window){
   const registration=await navigator.serviceWorker.ready;
   let subscription=await registration.pushManager.getSubscription();
   if(!subscription)subscription=await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:decodeVapidKey(config.vapid_public_key)});
   const saved=await fanFetch('/api/push/subscribe',{method:'POST',body:JSON.stringify({subscription:subscription.toJSON()})});
   if(!saved.ok){const error=await saved.json();throw Error(error.error||'Could not save push subscription');}
   fanMessage(t('pushSaved'));
  }else{
   fanMessage(t('pushEnabledOpen'));
  }
  pollFanNotifications();
 }catch(error){fanMessage(error.message);}
});
let lastFanNotificationPoll=0;
setInterval(()=>{const interval=localStorage.getItem('kooora-data-saver')==='1'?120000:30000;const now=Date.now();if(now-lastFanNotificationPoll>=interval){lastFanNotificationPoll=now;pollFanNotifications();}},10000);

// Public catalogue and statistics browser. Every profile is built from stored records;
// standings and scorers are explicitly labelled as local data, not live-provider claims.
const directoryResults=document.querySelector('#directory-results');
async function searchDirectory(){if(!directoryResults)return;directoryResults.textContent='Loading catalogue…';const type=document.querySelector('#directory-type').value,query=document.querySelector('#directory-query').value.trim();try{const response=await fetch(`/api/catalog/${type}?q=${encodeURIComponent(query)}&limit=50`);const data=await response.json();if(!response.ok)throw Error(data.error||'Catalogue request failed');directoryResults.innerHTML=data.items.length?data.items.map(item=>`<button class="directory-card" type="button" data-profile-type="${type}" data-profile-id="${esc(item.id)}"><strong>${esc(type==='teams'?teamName(item.name):type==='leagues'?leagueName({league:item.name}):item.name)}</strong><small>${esc(item.country||item.kind||'Stored catalogue')}</small></button>`).join(''):'No matching imported catalogue records.';}catch(error){directoryResults.textContent=error.message;}}
document.querySelector('#directory-search')?.addEventListener('click',searchDirectory);
document.querySelector('#directory-query')?.addEventListener('keydown',event=>{if(event.key==='Enter')searchDirectory();});
document.querySelector('#directory-type')?.addEventListener('change',searchDirectory);
directoryResults?.addEventListener('click',async event=>{const card=event.target.closest('[data-profile-id]');if(!card)return;const target=document.querySelector('#profile-detail');target.hidden=false;target.textContent='Loading profile…';try{const response=await fetch(`/api/catalog/${card.dataset.profileType}/${encodeURIComponent(card.dataset.profileId)}`);const data=await response.json();if(!response.ok)throw Error(data.error||'Profile unavailable');const item=data.item;const matches=item.matches||[];target.innerHTML=`<div class="profile-head"><div><div class="eyebrow">${esc(item.entity_type||card.dataset.profileType.slice(0,-1))} PROFILE</div><h3>${esc(card.dataset.profileType==='teams'?teamName(item.name):card.dataset.profileType==='leagues'?leagueName({league:item.name}):item.name)}</h3><small>${esc(item.data_status||'stored')} · ${item.sources?.length||0} source records</small></div><button type="button" id="profile-close">Close</button></div>${item.recorded_goals!==undefined?`<p>Recorded goals: <strong>${esc(item.recorded_goals)}</strong></p><small>${esc(item.statistics_note)}</small>`:''}${item.sources?.length?`<p>Sources: ${item.sources.map(x=>esc(x.source)).join(', ')}</p>`:'<p>No linked source provenance is recorded for this profile.</p>'}${matches.length?`<h4>Stored matches</h4><div class="profile-matches">${matches.map(m=>`<div>${esc(teamName(m.home))} <b>${m.home_score??'–'} : ${m.away_score??'–'}</b> ${esc(teamName(m.away))} <small>${esc(label(m.status))}</small></div>`).join('')}</div>`:''}`;}catch(error){target.textContent=error.message;}});
document.querySelector('#profile-detail')?.addEventListener('click',event=>{if(event.target.id==='profile-close')event.currentTarget.hidden=true;});
async function loadMatchAnalytics(id){const box=document.querySelector('#match-analytics');if(!box)return;try{const r=await fetch('/api/analytics/match?match='+encodeURIComponent(id));if(!r.ok){box.hidden=true;box.innerHTML='';return;}const d=await r.json();box.innerHTML=`<div class="match-detail-head"><div><div class="eyebrow">${t('analyticsTitle')}</div><h3>${esc(teamName(d.home))} vs ${esc(teamName(d.away))}</h3></div><button type="button" id="analytics-close">${t('close')}</button></div>${d.xg&&d.xg.home&&d.xg.away?`<p><b>${esc(teamName(d.home))}</b> ${t('estXg')} <b>${esc(d.xg.home.estimate)}</b> (${t('scoredWord')} ${esc(d.xg.home.goals??'–')}) · <b>${esc(teamName(d.away))}</b> ${t('estXg')} <b>${esc(d.xg.away.estimate)}</b> (${t('scoredWord')} ${esc(d.xg.away.goals??'–')})<br><small>${esc(d.xg.label)} · ${t('modelWord')} ${esc(d.xg.model)} · ${t('backtestWord')} ${esc(d.xg.fit?.mae)} on ${esc(d.xg.fit?.team_matches)} ${t('teamMatchesWord')} — docs/XG_MODEL.md</small></p>`:''}${(d.comparison||[]).map(row=>{const t=(row.home||0)+(row.away||0)||1;return `<div class="cmp-row"><div class="cmp-bar home"><span style="width:${Math.round((row.home||0)/t*100)}%"></span></div><div class="cmp-label"><b>${esc(row.home??'–')}</b> ${esc(row.label)} <b>${esc(row.away??'–')}</b></div><div class="cmp-bar away"><span style="width:${Math.round((row.away||0)/t*100)}%"></span></div></div>`;}).join('')}${(d.timeline||[]).length?`<div class="tl-wrap"><div class="tl-strip">${d.timeline.map(e=>{const cls=e.type==='goal'||e.type==='penalty_goal'?'tl-goal':e.type==='yellow_card'?'tl-yellow':e.type==='red_card'?'tl-red':e.type==='substitution'?'tl-sub':'tl-other';const left=e.minute==null?1:Math.min(98,Math.max(1,e.minute/90*100));return `<span class="tl-dot ${cls}" style="left:${left}%" title="${esc(e.minute??'–')}′ ${esc(e.type)} — ${esc(e.player||'')} (${esc(e.team||'')})"></span>`;}).join('')}</div><small>${t('timelineNote')} ${esc(d.unavailable?.shot_map||'')} ${esc(d.unavailable?.momentum||'')}</small></div>`:''}`;box.hidden=false;document.querySelector('#analytics-close')?.addEventListener('click',()=>{box.hidden=true;box.innerHTML='';});try{const br=await fetch('/api/broadcast/match?match='+encodeURIComponent(id)+'&region=MENA');if(br.ok){const bd=await br.json();if(bd.channels?.length||bd.commentator){const line=document.createElement('p');line.innerHTML=`<small>${t('broadcastGuide')} (${esc(bd.region)}): <b>${esc((bd.channels||[]).join(', ')||'—')}</b>${bd.commentator?` · ${t('commentatorWord')}: <b>${esc(bd.commentator)}</b>`:''} · ${esc(bd.guide?.note||'')}</small>`;box.appendChild(line);}}}catch(error){/* guide is additive */}}catch(error){box.hidden=true;}}
document.addEventListener('click',event=>{if(event.target&&event.target.id==='match-detail-close'){const b=document.querySelector('#match-analytics');if(b){b.hidden=true;b.innerHTML='';}}});
async function loadPlayerProfile(name,team){const box=document.querySelector('#profile-detail');if(!box)return;box.hidden=false;box.innerHTML=tr('loadingProfile');box.scrollIntoView({behavior:'smooth',block:'nearest'});try{const r=await fetch('/api/players/profile?player='+encodeURIComponent(name)+(team?'&team='+encodeURIComponent(team):''));const d=await r.json();if(!r.ok)throw Error(d.error||'Profile unavailable');const t=d.totals||{};box.innerHTML=`<div class="match-detail-head"><div><div class="eyebrow">${tr('playerProfile')} · ${esc(d.source||'')}</div><h3>${esc(d.player)}${d.number?` #${esc(d.number)}`:''}</h3><small>${esc(teamName(d.team||''))} · ${esc(d.position||'—')}</small></div><button type="button" id="player-profile-close">${tr('close')}</button></div><p><b>${esc(t.appearances??0)}</b> ${tr('appsWord')} · <b>${esc(t.starts??0)}</b> ${tr('startsWord')} · <b>${esc(t.goals??0)}</b> ${tr('goalsWord')} · <b>${esc(t.assists??0)}</b> ${tr('assistsWord')} · <b>${esc(t.yellow_cards??0)}</b> ${tr('yellowWord')} · <b>${esc(t.red_cards??0)}</b> ${tr('redWord')}</p>${(d.history||[]).slice(0,10).map(h=>`<div class="match-event"><span>${esc(teamName(h.home||''))} <b>${h.home_score??'–'} : ${h.away_score??'–'}</b> ${esc(teamName(h.away||''))}</span><small>${esc(leagueName({league:h.league}))} · ${esc(h.role||'')}${h.rating?` · ★ ${esc(h.rating)} (model v1.0)`:''}${(h.events||[]).map(e=>` · ${esc(e.type)}${e.minute==null?'':' '+esc(e.minute)+'′'}`).join('')}</small></div>`).join('')}<small>${tr('playerCoverage').replace('{a}',esc(d.coverage?.matches_with_player_data??'—')).replace('{b}',esc(d.coverage?.finished_matches??'—'))} ${tr('notSupplied')}: ${esc((d.unavailable||[]).join('; '))}</small>`;document.querySelector('#player-profile-close')?.addEventListener('click',()=>{box.hidden=true;box.innerHTML='';});}catch(error){box.textContent=error.message;}}
document.addEventListener('click',event=>{const button=event.target.closest('[data-player-link]');if(!button)return;loadPlayerProfile(button.dataset.player||'',button.dataset.team||'');});
async function loadPublicStats(){const standingsBox=document.querySelector('#standings-results'),scorersBox=document.querySelector('#scorers-results'),assistsBox0=document.querySelector('#assists-results');if(standingsBox&&!standingsBox.dataset.loaded)standingsBox.innerHTML=`<p class="state">${esc(t('statsLoading'))}</p>`+linesSkeletonHtml(1);if(scorersBox&&!scorersBox.dataset.loaded)scorersBox.innerHTML=linesSkeletonHtml(1);if(assistsBox0&&!assistsBox0.dataset.loaded)assistsBox0.innerHTML=linesSkeletonHtml(1);try{const [tableResponse,scorerResponse,assistResponse]=await Promise.all([fetch('/api/stats/standings'),fetch('/api/stats/top-scorers'),fetch('/api/stats/top-assists')]);const [table,scorers,assists]=await Promise.all([tableResponse.json(),scorerResponse.json(),assistResponse.json()]);if(!tableResponse.ok||!scorerResponse.ok)throw Error('Statistics unavailable');if(standingsBox)standingsBox.dataset.loaded='1';if(scorersBox)scorersBox.dataset.loaded='1';if(assistsBox0)assistsBox0.dataset.loaded='1';document.querySelector('#standings-results').innerHTML=table.items.length?`<small>Based on stored final results only</small>${freshnessHtml(table)}<div class="table-scroll"><table><thead><tr><th>Club</th><th>P</th><th>GD</th><th>Pts</th></tr></thead><tbody>${table.items.map(x=>`<tr><td>${esc(teamName(x.team))}</td><td>${esc(x.played)}</td><td>${esc(x.gd)}</td><td><b>${esc(x.points)}</b></td></tr>`).join('')}</tbody></table></div>`:'No final match results stored.';document.querySelector('#scorers-results').innerHTML=scorers.items.length?`<small>Based on locally recorded goal events only</small>${scorers.items.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(teamName(x.team||''))}</small></span><b>${esc(x.goals)}</b></div>`).join('')}`:'No recorded goals available.';const assistsBox=document.querySelector('#assists-results');if(assistsBox)assistsBox.innerHTML=(assists.items||[]).length?`<small>Based on persisted goal events only</small>${assists.items.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(teamName(x.team||''))}</small></span><b>${esc(x.assists)}</b></div>`).join('')}`:'No recorded assists available.';loadRatingsPanels();loadBroadcastGuide();}catch(error){const errHtml=errorStateHtml(error.message,'stats');document.querySelector('#standings-results').innerHTML=errHtml;document.querySelector('#scorers-results').innerHTML=errHtml;const ab=document.querySelector('#assists-results');if(ab)ab.innerHTML=errHtml;}}
retryActions.stats=()=>loadPublicStats();
async function loadBroadcastGuide(){const box=document.querySelector('#broadcast-results');if(!box)return;try{const r=await fetch('/api/broadcast/guide?region=MENA');const d=await r.json();box.innerHTML=(d.entries||[]).length?`<small>${esc(d.guide?.note||'Editorial guide')}</small>${d.entries.map(e=>`<div class="scorer-row"><span>${esc(leagueName({league:e.league}))} <small>${esc(e.note||'')}</small></span><b>${esc((e.channels||[]).join(', '))}</b></div>`).join('')}`:'No guide entries yet.';}catch(error){box.innerHTML=errorStateHtml('Guide unavailable.','broadcast');}}
retryActions.broadcast=()=>loadBroadcastGuide();
async function loadRatingsPanels(){try{const [seasonResponse,totwResponse]=await Promise.all([fetch('/api/ratings/season?limit=10'),fetch('/api/ratings/team-of-the-week')]);const [season,totw]=await Promise.all([seasonResponse.json(),totwResponse.json()]);const ratedBox=document.querySelector('#rated-results');if(ratedBox){ratedBox.dataset.loaded='1';ratedBox.innerHTML=(season.items||[]).length?`<small>Average of match ratings · appearances shown · model v${esc(season.methodology_version||'1.0')}</small>${season.items.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(teamName(x.team||''))} · ${esc(x.appearances)} ${t('appsWord')}</small></span><b>${esc(x.average_rating)}</b></div>`).join('')}`:'No ratings computed yet.';}const totwBox=document.querySelector('#totw-results');if(totwBox){totwBox.dataset.loaded='1';totwBox.innerHTML=(totw.players||[]).length?`<small>${esc(totw.window?.from||'')} → ${esc(totw.window?.to||'')} · best single-match rating</small>${totw.players.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(x.position_group)} · ${esc(teamName(x.team||''))}</small></span><b>${esc(x.rating)}</b></div>`).join('')}`:'No team of the week yet.';}}catch(error){const errHtml=errorStateHtml(error.message,'ratings');const rb=document.querySelector('#rated-results');if(rb&&!rb.dataset.loaded)rb.innerHTML=errHtml;const tb=document.querySelector('#totw-results');if(tb&&!tb.dataset.loaded)tb.innerHTML=errHtml;}}
retryActions.ratings=()=>loadRatingsPanels();
searchDirectory();loadPublicStats();


// Scouting and squad intelligence. The API uses canonical identities and supplied
// statistics only; missing positions and lineup slots remain explicitly unclassified.
const scoutPlayers=document.querySelector('#scout-player-results');
async function searchScoutPlayers(){
 if(!scoutPlayers)return;
 scoutPlayers.innerHTML='<p class="state">Loading player profiles…</p>'+linesSkeletonHtml(2);
 const query=document.querySelector('#scout-player-query').value.trim();
 const position=document.querySelector('#scout-position').value;
 try{
  const response=await fetch(`/api/scouting/players?q=${encodeURIComponent(query)}&position=${encodeURIComponent(position)}&limit=50`);
  const data=await response.json();if(!response.ok)throw Error(data.error||'Scouting search failed');
  scoutPlayers.innerHTML=data.items.length?`<small>${esc(data.count)} canonical player profiles · linked statistics only</small><div class="scout-player-grid">${data.items.map(p=>`<article class="scout-player"><strong>${esc(p.player)}</strong><span>${esc(p.position||'Position unavailable')} · ${esc(p.position_group)}</span><span>${esc(p.appearances)} apps · ${esc(p.goals)} G · ${esc(p.assists)} A</span><span>${p.contributions_per_90===null?'No per-90 sample':esc(p.contributions_per_90)+' contributions/90'}</span><button type="button" data-scout-similar="${esc(p.player_id)}">Compare similar players</button></article>`).join('')}</div>`:'No canonical player profiles match this search.';
 }catch(error){scoutPlayers.innerHTML=errorStateHtml(error.message,'scout');}
}
retryActions.scout=()=>searchScoutPlayers();
document.querySelector('#scout-search')?.addEventListener('click',searchScoutPlayers);
document.querySelector('#scout-player-query')?.addEventListener('keydown',e=>{if(e.key==='Enter')searchScoutPlayers();});
scoutPlayers?.addEventListener('click',async e=>{
 const button=e.target.closest('[data-scout-similar]');if(!button)return;
 lastSimilarId=button.dataset.scoutSimilar;
 const target=document.querySelector('#scout-similar-result');target.hidden=false;target.innerHTML='<p class="state">Finding same-position peers…</p>'+linesSkeletonHtml(1);
 try{const response=await fetch(`/api/scouting/players/similar?player_id=${encodeURIComponent(button.dataset.scoutSimilar)}&limit=10`);const data=await response.json();if(!response.ok)throw Error(data.error||'Comparison unavailable');
 const item=data.item;target.innerHTML=`<h3>Similar players · ${esc(item.position_group)}</h3><p>${esc(item.note)}</p>${item.items.length?item.items.map(p=>`<div class="scout-row"><strong>${esc(p.player)}</strong><span>${esc(p.position||'')} · ${esc(p.contributions_per_90??'—')} contributions/90 · ${esc(p.appearances)} apps</span></div>`).join(''):'No same-position peers with imported canonical profiles.'}`;
 }catch(error){target.innerHTML=errorStateHtml(error.message,'scoutSimilar');}
});
let lastSimilarId='';
retryActions.scoutSimilar=()=>{if(!lastSimilarId)return;const target=document.querySelector('#scout-similar-result');if(target){target.hidden=false;target.innerHTML='<p class="state">Finding same-position peers…</p>'+linesSkeletonHtml(1);}fetch(`/api/scouting/players/similar?player_id=${encodeURIComponent(lastSimilarId)}&limit=10`).then(r=>r.json().then(data=>{if(!r.ok)throw Error(data.error||'Comparison unavailable');const item=data.item;target.innerHTML=`<h3>Similar players · ${esc(item.position_group)}</h3><p>${esc(item.note)}</p>${item.items.length?item.items.map(p=>`<div class="scout-row"><strong>${esc(p.player)}</strong><span>${esc(p.position||'')} · ${esc(p.contributions_per_90??'—')} contributions/90 · ${esc(p.appearances)} apps</span></div>`).join(''):'No same-position peers with imported canonical profiles.'}`;})).catch(error=>{target.innerHTML=errorStateHtml(error.message,'scoutSimilar');});};
document.querySelector('#scout-team-load')?.addEventListener('click',async()=>{
 const teamId=document.querySelector('#scout-team-id').value.trim(),formation=document.querySelector('#scout-formation').value;
 const target=document.querySelector('#scout-team-report'),recommend=document.querySelector('#scout-recommendations');
 if(!teamId){target.textContent='Enter a canonical team ID.';return;}
 target.innerHTML='<p class="state">Analysing squad…</p>'+linesSkeletonHtml(2);recommend.textContent='';
 try{
  const url=`/api/scouting/teams/${encodeURIComponent(teamId)}/squad?formation=${encodeURIComponent(formation)}`;
  const response=await fetch(url);const data=await response.json();if(!response.ok)throw Error(data.error||'Squad analysis unavailable');
  const item=data.item,needs=item.squad_balance.needs;
  target.innerHTML=`<div class="scout-report-head"><div><h3>${esc(item.team)}</h3><small>${esc(item.roster_count)} imported players · ${esc(formation)}</small></div><a class="scout-download" href="/api/scouting/teams/${encodeURIComponent(teamId)}/report.json?formation=${encodeURIComponent(formation)}">Download JSON report ↓</a></div>
  <h4>Squad balance</h4><div class="scout-need-grid">${needs.map(n=>`<div class="scout-need"><strong>${esc(n.position_group)}</strong><span>${esc(n.roster_count)} / ${esc(n.target_count)}</span><small>${esc(n.shortage)} short · ${esc(n.status)}</small></div>`).join('')}</div>
  <h4>Statistical starting XI draft</h4><p>${esc(item.suggested_lineup.methodology)}</p><div class="scout-lineup">${item.suggested_lineup.slots.map((slot,i)=>`<div><small>${i+1}. ${esc(slot.slot)}</small><strong>${esc(slot.player||'Unfilled slot')}</strong></div>`).join('')}</div>`;
  const recResponse=await fetch(`/api/scouting/teams/${encodeURIComponent(teamId)}/recommendations?min_appearances=5&limit=20`);
  const rec=await recResponse.json();if(!recResponse.ok)throw Error(rec.error||'Recommendations unavailable');
  recommend.innerHTML=`<h4>Players matching recorded positional gaps</h4><p>${esc(rec.methodology)}</p>${rec.items.length?rec.items.map(p=>`<div class="scout-row"><strong>${esc(p.player)}</strong><span>${esc(p.position||p.position_group)} · ${esc(p.contributions_per_90)} contributions/90 · ${esc(p.appearances)} apps</span></div>`).join(''):'No candidates currently meet the sample and position-gap filters.'}`;
 }catch(error){target.innerHTML=errorStateHtml(error.message,'squad');recommend.textContent='';}
});
retryActions.squad=()=>document.querySelector('#scout-team-load')?.click();

// League news from the live provider (Iteration 49). When the provider is
// off the endpoint reports itself unavailable and the section says so.
const newsList=document.querySelector('#news-list'),newsState=document.querySelector('#news-state');
function renderNews(data){if(!newsList)return;lastNewsData=data;const items=Array.isArray(data.items)?data.items:[];if(!items.length){newsState.textContent=data.note||t('newsUnavailable');newsList.innerHTML='';return;}newsState.innerHTML=`${items.length} ${t('storiesWord')} · ${t('sourceWord')}: ${esc(data.source||'')} ${freshnessHtml(data)}`;newsList.innerHTML=items.map(a=>a.kind==='report'?`<article class="news-card"><div class="news-body"><small><span class="live">${esc(a.label||'تقرير كووورة برو')}</span> · ${esc(leagueName({league:a.league}))}${a.published?' · '+esc(new Date(a.published).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):''}</small><h3><a href="${esc(a.link)}">${esc(a.headline)}</a></h3><p>${esc(a.description||'')}</p></div></article>`:`<article class="news-card">${a.image?`<img class="news-img" src="${esc(a.image)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:''}<div class="news-body"><small>${esc(leagueName({league:a.league}))}${a.published?' · '+esc(new Date(a.published).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):''}</small><h3>${a.link?`<a href="${esc(a.link)}" target="_blank" rel="noopener">${esc(a.headline)}</a>`:esc(a.headline)}</h3><p>${esc(a.description||'')}</p></div></article>`).join('');}
async function loadNews(){
 if(!newsList)return;
 if(!lastNewsData){newsState.textContent=t('newsLoading');newsList.innerHTML='<div class="skeleton-groups" aria-hidden="true">'+('<article class="news-card"><div class="news-body"><div class="skel-line w40"></div><div class="skel-line w80"></div><div class="skel-line w60"></div></div></article>').repeat(3)+'</div>';}
 try{
  const response=await fetch('/api/news?limit=12'); const data=await response.json();
  if(!response.ok)throw Error(data.error||'News unavailable');
  renderNews(data);
 }catch(_error){newsState.innerHTML='';newsList.innerHTML=errorStateHtml(t('newsUnavailable'),'news');}
}
retryActions.news=()=>loadNews();
loadNews();

// Transparent historical match probability tools (never uses demo fixtures as evidence).
const predictionResult=document.querySelector('#prediction-result');
document.querySelector('#prediction-run')?.addEventListener('click',async()=>{
 const fixture=document.querySelector('#prediction-fixture').value.trim();
 const home=document.querySelector('#prediction-home').value.trim();
 const away=document.querySelector('#prediction-away').value.trim();
 const league=document.querySelector('#prediction-league').value.trim();
 if(!fixture&&(!home||!away)){predictionResult.textContent='Enter a fixture ID or both home and away team IDs.';return;}
 const params=new URLSearchParams();if(fixture)params.set('fixture_id',fixture);else{params.set('home_id',home);params.set('away_id',away);}if(league)params.set('league_id',league);
 predictionResult.textContent='Calculating from stored completed results…';
 try{
  const response=await fetch(`/api/predictions/match?${params}`),data=await response.json();
  if(!response.ok)throw Error(data.error||'Prediction unavailable');
  const item=data.item,probs=item.probabilities,labels=[['Home win','home_win'],['Draw','draw'],['Away win','away_win'],['Over 1.5 goals','over_1_5_goals'],['Over 2.5 goals','over_2_5_goals'],['Over 3.5 goals','over_3_5_goals'],['Both teams score','both_teams_to_score']];
  predictionResult.innerHTML=`<div class="scout-report-head"><div><h3>Match probability estimate</h3><small>Confidence: ${esc(item.evidence.confidence)} · ${esc(item.evidence.completed_matches)} completed matches</small></div><strong>${esc(item.expected_goals.home)} – ${esc(item.expected_goals.away)} expected goals</strong></div>
  <div class="scout-need-grid">${labels.map(([label,key])=>`<div class="scout-need"><strong>${esc(label)}</strong><span>${esc(probs[key])}%</span><div class="probability-track"><i style="width:${Math.max(0,Math.min(100,Number(probs[key])||0))}%"></i></div></div>`).join('')}</div>
  <p>${esc(item.methodology)}</p><p><strong>Sample:</strong> ${esc(item.evidence.home_team_matches)} home-team matches · ${esc(item.evidence.away_team_matches)} away-team matches.</p>
  <ul>${item.limitations.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`;
 }catch(error){predictionResult.innerHTML=errorStateHtml(error.message,'predict');}
});
retryActions.predict=()=>document.querySelector('#prediction-run')?.click();
document.querySelector('#prediction-evaluate')?.addEventListener('click',async()=>{
 const target=document.querySelector('#prediction-evaluation');
 const league=document.querySelector('#prediction-eval-league').value.trim();
 const minimum=document.querySelector('#prediction-min-train').value||'12';
 const params=new URLSearchParams({min_train:minimum});if(league)params.set('league_id',league);
 target.textContent='Running chronological holdout evaluation…';
 try{
  const response=await fetch(`/api/predictions/evaluate?${params}`),data=await response.json();
  if(!response.ok)throw Error(data.error||'Evaluation unavailable');
  const m=data.metrics;
  target.innerHTML=`<h3>Walk-forward evaluation</h3><div class="scout-need-grid"><div class="scout-need"><strong>Test predictions</strong><span>${esc(data.test_predictions)}</span></div><div class="scout-need"><strong>Accuracy</strong><span>${m?esc(m.accuracy)+'%':'—'}</span></div><div class="scout-need"><strong>Multiclass Brier</strong><span>${m?esc(m.multiclass_brier_score):'—'}</span></div><div class="scout-need"><strong>Log loss</strong><span>${m?esc(m.log_loss):'—'}</span></div></div><p>${esc(data.methodology)}</p><p>${esc(data.warning)}</p>`;
 }catch(error){target.innerHTML=errorStateHtml(error.message,'eval');}
});
retryActions.eval=()=>document.querySelector('#prediction-evaluate')?.click();

/* Phase 6: Elo top teams + model comparison, inside the predictions
   (intelligence) section. Both endpoints compute locally from stored
   completed non-demo fixtures; nothing is fetched from a ratings feed
   and no number is shown that the API did not return. */
function eloTeamLabel(teamId){const raw=String(teamId||'');const base=raw.startsWith('team:')?raw.slice(5):raw;return base.replace(/[-_]+/g,' ').replace(/(^|\s)\S/g,c=>c.toUpperCase());}
async function loadEloPanel(){
 const target=document.querySelector('#elo-result');if(!target)return;
 const league=document.querySelector('#elo-league')?.value.trim()||'';
 const cmpParams=new URLSearchParams({min_train:'12'});if(league)cmpParams.set('league_id',league);
 target.innerHTML=`<p class="state">${esc(t('eloLoading'))}</p>`+linesSkeletonHtml(2);
 try{
  const [eloRes,cmpRes]=await Promise.all([fetch('/api/ratings/elo'+(league?'?league_id='+encodeURIComponent(league):'')),fetch(`/api/predictions/compare?${cmpParams}`)]);
  const [elo,cmp]=await Promise.all([eloRes.json(),cmpRes.json()]);
  if(!eloRes.ok)throw Error(elo.error||t('eloError'));
  const items=(elo.items||[]).slice(0,15);
  if(!items.length){target.innerHTML=`<p>${esc(t('eloEmpty'))}</p>`;return;}
  const modelNames={poisson:'Poisson',elo:'Elo',league_frequency:'League frequency',home_win_prior:'Home-win prior'};
  const cmpRows=cmpRes.ok&&cmp.models?Object.entries(cmp.models).map(([name,entry])=>{const m=entry.metrics||{};return `<tr><td>${esc(modelNames[name]||name)}</td><td>${m.accuracy!=null?esc(m.accuracy)+'%':'—'}</td><td>${m.multiclass_brier_score!=null?esc(m.multiclass_brier_score):'—'}</td><td>${m.log_loss!=null?esc(m.log_loss):'—'}</td></tr>`;}).join(''):'';
  target.innerHTML=`<h3>${esc(t('eloTitle'))}</h3><p><small>${esc(t('eloAsOf'))}: ${esc(elo.as_of||'—')} · ${esc(elo.teams)} ${esc(t('eloTeamsWord'))} · ${esc(elo.matches_counted)} ${esc(t('matchesWord'))}</small></p><div class="table-scroll"><table><thead><tr><th>#</th><th>${esc(t('teamWord'))}</th><th>${esc(t('ratingWord'))}</th><th>${esc(t('matchesWord'))}</th></tr></thead><tbody>${items.map(x=>`<tr><td>${esc(x.rank)}</td><td>${esc(eloTeamLabel(x.team_id))}</td><td><b>${esc(x.rating)}</b></td><td>${esc(x.matches)}</td></tr>`).join('')}</tbody></table></div><small>${esc(elo.provenance||'')}</small>${cmpRows?`<h3>${esc(t('compareTitle'))}</h3><p><small>${esc(t('testMatchesWord'))}: ${esc(cmp.test_predictions)} · ${esc(cmp.test_set||'')}</small></p><div class="table-scroll"><table><thead><tr><th>${esc(t('modelWord'))}</th><th>${esc(t('accuracyWord'))}</th><th>${esc(t('brierWord'))}</th><th>${esc(t('logLossWord'))}</th></tr></thead><tbody>${cmpRows}</tbody></table></div><p>${esc(cmp.methodology||'')}</p><p>${esc(cmp.warning||'')}</p>`:''}<p><small>${esc(elo.methodology||'')}</small></p>`;
 }catch(error){target.innerHTML=errorStateHtml(error.message,'elo');}
}
retryActions.elo=()=>loadEloPanel();
document.querySelector('#elo-load')?.addEventListener('click',loadEloPanel);

// Match chat uses authenticated fetch streaming because EventSource cannot set a Bearer header.
let communityChatAbort=null,communityChatMatch='';
async function communityStartChat(matchId){
 if(!fanToken){communityMessage('Sign in to join match chat.');return;}
 if(communityChatAbort)communityChatAbort.abort();
 communityChatAbort=new AbortController();communityChatMatch=matchId;
 const box=document.querySelector('#community-chat-messages');box.textContent='Connecting to match chat…';
 try{
  const history=await fanFetch('/api/community/chat/'+encodeURIComponent(matchId)+'/messages?limit=50');
  const data=await history.json();if(!history.ok)throw Error(data.error||'Chat unavailable');
  box.innerHTML=(data.items||[]).map(m=>`<p><strong>@${esc(m.username)}</strong> ${esc(m.content)}</p>`).join('')||'<p>No messages yet. Start the conversation.</p>';
  const response=await fetch('/api/community/chat/'+encodeURIComponent(matchId)+'/stream',{headers:{Authorization:'Bearer '+fanToken},signal:communityChatAbort.signal});
  if(!response.ok)throw Error('Could not connect to live chat');
  const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='';
  while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});const chunks=buffer.split('\n\n');buffer=chunks.pop()||'';for(const chunk of chunks){const line=chunk.split('\n').find(x=>x.startsWith('data: '));if(!line)continue;try{const m=JSON.parse(line.slice(6));if(m.match_id===communityChatMatch){box.insertAdjacentHTML('beforeend',`<p><strong>@${esc(m.username)}</strong> ${esc(m.content)}</p>`);box.scrollTop=box.scrollHeight;}}catch{}}}
 }catch(error){if(error.name!=='AbortError')communityMessage(error.message);}
}
document.querySelector('#community-chat-select').addEventListener('submit',event=>{event.preventDefault();communityStartChat(document.querySelector('#community-chat-match').value.trim());});
document.querySelector('#community-chat-form').addEventListener('submit',async event=>{
 event.preventDefault();if(!fanToken){communityMessage('Sign in to send a chat message.');return;}if(!communityChatMatch){communityMessage('Choose a match first.');return;}
 const input=document.querySelector('#community-chat-content');const content=input.value.trim();if(!content)return;
 try{const r=await fanFetch('/api/community/chat/messages',{method:'POST',body:JSON.stringify({match_id:communityChatMatch,content})});const d=await r.json();if(!r.ok)throw Error(d.error||'Message could not be sent');input.value='';}catch(e){communityMessage(e.message);}
});
document.querySelector('#community-badges-refresh').addEventListener('click',async()=>{
 const root=document.querySelector('#community-badges');if(!fanToken){root.textContent='Sign in to view your supporter badges.';return;}
 try{const r=await fanFetch('/api/community/badges');const d=await r.json();if(!r.ok)throw Error(d.error);root.innerHTML=d.badges.map(b=>`<span class="fan-badge" title="${b.progress}/${b.threshold}">${b.earned?'🏅':'🔒'} ${esc(b.name)}</span>`).join('');}catch(e){root.textContent=e.message;}
});
document.querySelector('#community-feed').addEventListener('click',async event=>{
 const report=event.target.closest('[data-community-report]');if(!report)return;
 if(!fanToken){communityMessage('Sign in to report content.');return;}
 const reason=window.prompt('Report reason: spam, harassment, hate, impersonation, misinformation, other','spam');if(!reason)return;
 try{const r=await fanFetch('/api/community/reports',{method:'POST',body:JSON.stringify({target_type:'post',target_id:report.dataset.communityReport,reason,details:''})});const d=await r.json();if(!r.ok)throw Error(d.error||'Report failed');communityMessage('Report sent to moderators.');}catch(e){communityMessage(e.message);}
});
// Refresh the fixture list periodically; provider data is cached server-side to respect rate limits.
let lastFixtureRefresh=0;
setInterval(()=>{const interval=localStorage.getItem('kooora-data-saver')==='1'?120000:30000;const now=Date.now();if(!document.hidden&&now-lastFixtureRefresh>=interval){lastFixtureRefresh=now;load();}},10000);


// Global football community: public reading, authenticated participation.
const communityState=document.querySelector('#community-state');
function communityMessage(text){communityState.textContent=text||'';}
async function communityLoadPosts(matchId=''){
 const url='/api/community/posts?limit=40'+(matchId?'&match_id='+encodeURIComponent(matchId):'');
 const response=await fetch(url);const data=await response.json();
 const root=document.querySelector('#community-feed');
 root.innerHTML=data.items?.length?data.items.map(post=>`<article class="community-post" data-post="${esc(post.id)}"><div class="community-meta"><strong>@${esc(post.username)}</strong><span>${new Date(post.created_at*1000).toLocaleString()}</span>${post.match_id?`<span>Match ${esc(post.match_id)}</span>`:''}${post.team_id?`<span>${esc(post.team_id)}</span>`:''}</div><p>${esc(post.content)}</p><div class="community-actions"><button type="button" data-community-like="${esc(post.id)}">${post.liked_by_me?'♥ Liked':'♡ Like'} · ${post.likes}</button><button type="button" data-community-react="${esc(post.id)}" data-reaction="love">❤️ ${post.reactions?.love||0}</button><button type="button" data-community-react="${esc(post.id)}" data-reaction="fire">🔥 ${post.reactions?.fire||0}</button><button type="button" data-community-react="${esc(post.id)}" data-reaction="football">⚽ ${post.reactions?.football||0}</button><button type="button" data-community-react="${esc(post.id)}" data-reaction="clap">👏 ${post.reactions?.clap||0}</button><button type="button" data-community-comments="${esc(post.id)}">Comments · ${post.comments}</button><button type="button" data-community-user="${esc(post.username)}">View supporter</button><button type="button" data-community-report="${esc(post.id)}">Report</button></div><div class="community-comments" id="community-comments-${esc(post.id)}" hidden></div></article>`).join(''):'<p class="fan-note">No community posts yet. Be the first to start the conversation.</p>';
}
async function communityLoadPolls(){
 const response=await fetch('/api/community/polls');const data=await response.json();const root=document.querySelector('#community-polls');
 root.innerHTML=data.items?.length?data.items.map(p=>`<article class="community-card"><div class="community-meta"><strong>@${esc(p.username)}</strong><span>${p.total_votes} votes</span>${p.match_id?`<span>Match ${esc(p.match_id)}</span>`:''}</div><h4>${esc(p.question)}</h4>${p.options.map((option,index)=>`<button class="community-option" type="button" data-poll="${esc(p.id)}" data-option="${index}" >${esc(option)} · ${p.counts[index]} votes</button><div class="community-bar"><span style="width:${p.total_votes?Math.round(p.counts[index]/p.total_votes*100):0}%"></span></div>`).join('')}${p.my_vote!==null?'<small>Your vote is recorded. One vote per account; you can change it.</small>':''}</article>`).join(''):'<p class="fan-note">No polls yet. Create the first fan poll.</p>';
}
communityLoadPosts();communityLoadPolls();
document.querySelector('#community-post-form').addEventListener('submit',async event=>{
 event.preventDefault();if(!fanToken){communityMessage('Sign in with your fan account before publishing.');return;}
 const content=document.querySelector('#community-post-content').value.trim();
 const payload={content,team_id:document.querySelector('#community-post-team').value.trim()||null,match_id:document.querySelector('#community-post-match').value.trim()||null};
 try{const response=await fanFetch('/api/community/posts',{method:'POST',body:JSON.stringify(payload)});const data=await response.json();if(!response.ok)throw Error(data.error||'Could not publish');event.currentTarget.reset();communityMessage('Post published.');await communityLoadPosts(payload.match_id||'');}catch(error){communityMessage(error.message);}
});
document.querySelector('#community-filter-form').addEventListener('submit',event=>{event.preventDefault();communityLoadPosts(document.querySelector('#community-filter-match').value.trim());});
document.querySelector('#community-clear-filter').addEventListener('click',()=>{document.querySelector('#community-filter-match').value='';communityLoadPosts();});
document.querySelector('#community-feed').addEventListener('click',async event=>{
 const like=event.target.closest('[data-community-like]'),comments=event.target.closest('[data-community-comments]'),user=event.target.closest('[data-community-user]');
 if(like){if(!fanToken){communityMessage('Sign in to like posts.');return;}try{const r=await fanFetch('/api/community/posts/'+encodeURIComponent(like.dataset.communityLike)+'/like',{method:'POST',body:'{}'});const d=await r.json();if(!r.ok)throw Error(d.error);await communityLoadPosts(document.querySelector('#community-filter-match').value.trim());}catch(e){communityMessage(e.message);}return;}
 const react=event.target.closest('[data-community-react]');if(react){if(!fanToken){communityMessage('Sign in to react to posts.');return;}try{const r=await fanFetch('/api/community/posts/'+encodeURIComponent(react.dataset.communityReact)+'/react',{method:'POST',body:JSON.stringify({reaction:react.dataset.reaction})});const d=await r.json();if(!r.ok)throw Error(d.error);await communityLoadPosts(document.querySelector('#community-filter-match').value.trim());}catch(e){communityMessage(e.message);}return;}
 if(comments){const id=comments.dataset.communityComments,box=document.querySelector('#community-comments-'+CSS.escape(id));if(box.hidden){const r=await fetch('/api/community/posts/'+encodeURIComponent(id)+'/comments');const d=await r.json();box.innerHTML=(d.items||[]).map(c=>`<p><strong>@${esc(c.username)}</strong> ${esc(c.content)}</p>`).join('')||'<p>No comments yet.</p>';let form=box.querySelector('form');if(!form){form=document.createElement('form');form.className='community-controls';form.innerHTML='<input maxlength="1000" placeholder="Write a comment" required><button type="submit">Comment</button>';form.addEventListener('submit',async e=>{e.preventDefault();if(!fanToken){communityMessage('Sign in to comment.');return;}const content=form.querySelector('input').value;const response=await fanFetch('/api/community/posts/'+encodeURIComponent(id)+'/comments',{method:'POST',body:JSON.stringify({content})});const result=await response.json();if(!response.ok){communityMessage(result.error||'Comment failed');return;}await communityLoadPosts(document.querySelector('#community-filter-match').value.trim());});box.append(form);}box.hidden=false;}else box.hidden=true;return;}
 if(user){document.querySelector('#community-username').value=user.dataset.communityUser;document.querySelector('#community-user-form').requestSubmit();}
});
document.querySelector('#community-poll-form').addEventListener('submit',async event=>{
 event.preventDefault();if(!fanToken){communityMessage('Sign in to create a poll.');return;}
 const options=document.querySelector('#community-poll-options').value.split(',').map(x=>x.trim()).filter(Boolean);
 const payload={question:document.querySelector('#community-poll-question').value,options,match_id:document.querySelector('#community-poll-match').value.trim()||null};
 try{const r=await fanFetch('/api/community/polls',{method:'POST',body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw Error(d.error||'Poll creation failed');event.currentTarget.reset();communityMessage('Poll created.');await communityLoadPolls();}catch(e){communityMessage(e.message);}
});
document.querySelector('#community-polls').addEventListener('click',async event=>{
 const button=event.target.closest('[data-poll]');if(!button)return;if(!fanToken){communityMessage('Sign in to vote.');return;}
 try{const r=await fanFetch('/api/community/polls/'+encodeURIComponent(button.dataset.poll)+'/vote',{method:'POST',body:JSON.stringify({option_index:Number(button.dataset.option)})});const d=await r.json();if(!r.ok)throw Error(d.error||'Vote failed');await communityLoadPolls();}catch(e){communityMessage(e.message);}
});
document.querySelector('#community-team-form').addEventListener('submit',async event=>{
 event.preventDefault();const id=document.querySelector('#community-team-id').value.trim();const root=document.querySelector('#community-team-page');
 try{const r=await fetch('/api/community/teams/'+encodeURIComponent(id));const d=await r.json();if(!r.ok)throw Error(d.error||'Team not found');root.innerHTML=`<article class="community-card"><h4>${esc(d.team.name)}</h4><p>${esc(d.team.country||'')} · ${d.followers} supporters following this club in KOOORA PRO</p>${d.posts.map(post=>`<p><strong>@${esc(post.username)}</strong> ${esc(post.content)}</p>`).join('')||'<p>No fan posts yet.</p>'}</article>`;}catch(e){root.textContent=e.message;}
});
document.querySelector('#community-user-form').addEventListener('submit',async event=>{
 event.preventDefault();const username=document.querySelector('#community-username').value.trim();const root=document.querySelector('#community-user-profile');
 try{const r=await fetch('/api/community/users/'+encodeURIComponent(username));const d=await r.json();if(!r.ok)throw Error(d.error||'Supporter not found');const p=d.profile;root.innerHTML=`<article class="community-card"><h4>@${esc(p.username)}</h4><p>${p.followers} followers · ${p.following} following · ${p.post_count} posts</p><button id="community-follow-toggle" data-user-id="${esc(p.id)}" data-following="${p.is_following}">${p.is_following?'Unfollow':'Follow supporter'}</button><button type="button" data-user-action="block" data-user-id="${esc(p.id)}">Block</button><button type="button" data-user-action="mute" data-user-id="${esc(p.id)}">Mute</button>${d.posts.map(post=>`<p>${esc(post.content)}</p>`).join('')}</article>`;}catch(e){root.textContent=e.message;}
});
document.querySelector('#community-user-profile').addEventListener('click',async event=>{
 const safety=event.target.closest('[data-user-action]');
 if(safety){if(!fanToken){communityMessage('Sign in to block or mute supporters.');return;}try{const r=await fanFetch('/api/community/'+safety.dataset.userAction,{method:'POST',body:JSON.stringify({user_id:safety.dataset.userId})});const d=await r.json();if(!r.ok)throw Error(d.error||'Action failed');communityMessage(safety.dataset.userAction==='block'?'Supporter blocked.':'Supporter muted.');}catch(e){communityMessage(e.message);}return;}
 const button=event.target.closest('#community-follow-toggle');if(!button)return;if(!fanToken){communityMessage('Sign in to follow supporters.');return;}
 const path=button.dataset.following==='true'?'/api/community/unfollow':'/api/community/follow';
 const r=await fanFetch(path,{method:'POST',body:JSON.stringify({user_id:button.dataset.userId})});const d=await r.json();if(!r.ok){communityMessage(d.error||'Follow action failed');return;}document.querySelector('#community-user-form').requestSubmit();
});
document.querySelector('#community-rating-form').addEventListener('submit',async event=>{
 event.preventDefault();if(!fanToken){communityMessage('Sign in to rate players.');return;}
 const payload={player_id:document.querySelector('#community-player-id').value.trim(),rating:Number(document.querySelector('#community-player-rating').value)};
 try{const r=await fanFetch('/api/community/ratings',{method:'POST',body:JSON.stringify(payload)});const d=await r.json();if(!r.ok)throw Error(d.error||'Rating failed');const rr=await fetch('/api/community/players/'+encodeURIComponent(payload.player_id)+'/ratings');const stats=await rr.json();document.querySelector('#community-rating-result').textContent=`Your rating was saved. Community average: ${stats.average??'not available'} / 10 (${stats.count} ratings).`; }catch(e){document.querySelector('#community-rating-result').textContent=e.message;}
});


// ITERATION 32: installable mobile-first application shell and resilient preferences.
(()=>{
 const $=id=>document.getElementById(id);
 const settings=$('app-settings'),toggle=$('app-settings-toggle'),install=$('install-app');
 let installPrompt=null;
 const savedTheme=localStorage.getItem('kooora-theme')||'system';
 const saver=localStorage.getItem('kooora-data-saver')==='1';
 if($('app-theme'))$('app-theme').value=savedTheme;
 if($('data-saver'))$('data-saver').checked=saver;
 function applyTheme(value){
  document.documentElement.dataset.theme=value;
  localStorage.setItem('kooora-theme',value);
 }
 applyTheme(savedTheme);
 toggle?.addEventListener('click',()=>{
  settings.hidden=!settings.hidden;toggle.setAttribute('aria-expanded',String(!settings.hidden));
 });
 $('app-settings-close')?.addEventListener('click',()=>{settings.hidden=true;toggle?.setAttribute('aria-expanded','false');});
 $('app-theme')?.addEventListener('change',e=>applyTheme(e.target.value));
 $('data-saver')?.addEventListener('change',e=>{localStorage.setItem('kooora-data-saver',e.target.checked?'1':'0');if(typeof scheduleMatchRefresh==='function')scheduleMatchRefresh();});
 function connection(){
  const online=navigator.onLine;
  $('connection-state').textContent=online?'Online':'Offline';
  $('offline-banner').hidden=online;
  document.body.classList.toggle('is-offline',!online);
 }
 window.addEventListener('online',connection);window.addEventListener('offline',connection);connection();
 // PHASE 8: install experience. The offer appears only after real
 // engagement — a return visit (kooora-visit-count >= 2) or following a
 // team/competition — never on a first visit's first paint. Dismissing
 // starts a 14-day cooldown persisted on the device
 // (kooora-install-dismissed-at); a completed install is remembered
 // (kooora-installed). iOS Safari has no beforeinstallprompt event, so
 // engaged iOS visitors get an Arabic manual-steps sheet instead.
 const INSTALL_COOLDOWN_MS=14*24*60*60*1000;
 let visitCount=1;
 try{visitCount=Number(localStorage.getItem('kooora-visit-count')||'0')+1;localStorage.setItem('kooora-visit-count',String(visitCount));}catch(_){}
 let installEngaged=visitCount>=2;
 let installOffered=false;
 const isIOS=/iphone|ipad|ipod/i.test(navigator.userAgent)&&!window.MSStream;
 const isStandalone=window.matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
 function installCooldownActive(){
  try{
   if(localStorage.getItem('kooora-installed')==='1')return true;
   const at=Number(localStorage.getItem('kooora-install-dismissed-at')||'0');
   return at>0&&Date.now()-at<INSTALL_COOLDOWN_MS;
  }catch(_){return false;}
 }
 function ensureInstallUI(){
  if(document.getElementById('install-banner'))return;
  const banner=document.createElement('div');
  banner.id='install-banner';banner.className='install-banner';banner.hidden=true;banner.setAttribute('dir','rtl');
  banner.innerHTML='<img src="/icons/icon-192.png" alt="" width="44" height="44"><div class="install-banner-text"><strong>ثبّت تطبيق كووورة برو</strong><span>مباريات فرقك المفضلة على شاشتك الرئيسية — أسرع، وبدون فتح المتصفح كل مرة.</span></div><button type="button" id="install-accept">تثبيت</button><button type="button" id="install-dismiss" aria-label="ليس الآن">✕</button>';
  document.body.appendChild(banner);
  const sheet=document.createElement('div');
  sheet.id='ios-install-sheet';sheet.className='install-sheet';sheet.hidden=true;sheet.setAttribute('dir','rtl');
  sheet.innerHTML='<div class="install-sheet-card"><h3>تثبيت كووورة برو على آيفون</h3><ol><li>اضغط زر <b>المشاركة</b> في شريط سفاري السفلي (المربع الذي فيه سهم لأعلى).</li><li>مرّر القائمة واختر <b>«إضافة إلى الشاشة الرئيسية»</b>.</li><li>اضغط <b>«إضافة»</b> — ستظهر أيقونة كووورة برو على شاشتك الرئيسية كتطبيق.</li></ol><button type="button" id="ios-install-close">حسناً، فهمت</button></div>';
  document.body.appendChild(sheet);
  banner.querySelector('#install-accept').addEventListener('click',acceptInstall);
  banner.querySelector('#install-dismiss').addEventListener('click',dismissInstall);
  sheet.querySelector('#ios-install-close').addEventListener('click',()=>{sheet.hidden=true;dismissInstall();});
 }
 function showInstallBanner(){
  if(isStandalone||installCooldownActive())return;
  ensureInstallUI();
  document.getElementById('install-banner').hidden=false;
  if(install)install.hidden=false;
 }
 function maybeOfferInstall(){
  if(installOffered||!installEngaged||isStandalone)return;
  if(!installPrompt&&!isIOS)return;
  installOffered=true;showInstallBanner();
 }
 function dismissInstall(){
  try{localStorage.setItem('kooora-install-dismissed-at',String(Date.now()));}catch(_){}
  const banner=document.getElementById('install-banner');if(banner)banner.hidden=true;
 }
 async function acceptInstall(){
  if(installPrompt){
   installPrompt.prompt();
   const choice=await installPrompt.userChoice;
   installPrompt=null;
   if(choice&&choice.outcome==='accepted'){try{localStorage.setItem('kooora-installed','1');}catch(_){}}
   else dismissInstall();
   const banner=document.getElementById('install-banner');if(banner)banner.hidden=true;
   if(install)install.hidden=true;
   return;
  }
  if(isIOS){ensureInstallUI();document.getElementById('ios-install-sheet').hidden=false;}
 }
 window.addEventListener('beforeinstallprompt',event=>{
  event.preventDefault();installPrompt=event;
  if(install)install.hidden=false;
  maybeOfferInstall();
 });
 install?.addEventListener('click',acceptInstall);
 window.addEventListener('appinstalled',()=>{
  try{localStorage.setItem('kooora-installed','1');}catch(_){}
  installPrompt=null;if(install)install.hidden=true;
  const banner=document.getElementById('install-banner');if(banner)banner.hidden=true;
 });
 // Following a team or a competition is the strongest engagement signal.
 for(const formId of ['favorite-form','favorite-league-form']){
  document.getElementById(formId)?.addEventListener('submit',()=>{installEngaged=true;maybeOfferInstall();});
 }
 if(isIOS)maybeOfferInstall();
 if('serviceWorker' in navigator){
  window.addEventListener('load',()=>navigator.serviceWorker.register('/service-worker.js',{scope:'/'}).catch(()=>{}));
 }
 // Keep the existing account token across browser restarts; server expiry remains authoritative.
 const fanTokenNow=localStorage.getItem('kooora-fan-token');
 if(fanTokenNow&&!sessionStorage.getItem('kooora-fan-token'))sessionStorage.setItem('kooora-fan-token',fanTokenNow);
 // --- Iteration 53: per-club hub (صفحة النادي) -------------------------
 // Clicking any team name opens that club's own hub — profile, squad,
 // fixtures and results in organised tabs — fed only by stored data
 // from /api/teams/<id>/hub. Capture phase + stopPropagation keeps the
 // click from also opening the match centre underneath.
 const hubSection=document.querySelector('#club-hub');
 const hubContent=document.querySelector('#club-hub-content');
 function hubMatchRow(m){return `<div class="match-event"><span>${esc(teamName(m.home))} <b>${m.home_score??'–'} : ${m.away_score??'–'}</b> ${esc(teamName(m.away))}</span><small>${esc(m.league||'')} · ${esc(m.kickoff||'')} · ${esc(label(m.status))}${m.demo?' · DEMO':''}</small></div>`;}
 let lastHubId='';
 retryActions.hub=()=>{if(lastHubId)openTeamHub(lastHubId);};
 async function openTeamHub(teamId){
  if(!hubSection||!hubContent)return;
  lastHubId=teamId;
  hubSection.hidden=false;hubContent.innerHTML='<p class="state">جارٍ تحميل صفحة النادي…</p>'+linesSkeletonHtml(3);
  hubSection.scrollIntoView({behavior:'smooth',block:'start'});
  try{
   const r=await fetch('/api/teams/'+encodeURIComponent(teamId)+'/hub');
   const d=await r.json();if(!r.ok)throw Error(d.error||'Club hub unavailable');
   const hub=d.item,team=hub.team,meta=team.metadata||{},s=hub.stats||{};
   const form=(s.form||[]).map(f=>`<span class="hub-form hub-form-${esc(f)}">${esc(f)}</span>`).join(' ');
   const overview=`<div class="hub-stats"><div><b>${esc(s.played??0)}</b><span>مباريات</span></div><div><b>${esc(s.won??0)}</b><span>فوز</span></div><div><b>${esc(s.drawn??0)}</b><span>تعادل</span></div><div><b>${esc(s.lost??0)}</b><span>خسارة</span></div><div><b>${esc(s.goals_for??0)}:${esc(s.goals_against??0)}</b><span>الأهداف</span></div><div><b>${esc(s.points??0)}</b><span>نقاط</span></div></div>${form?`<p>آخر النتائج: ${form}</p>`:''}${meta.venue?`<p>الملعب: <b>${esc(meta.venue)}</b>${meta.venue_location?` · ${esc(meta.venue_location)}`:''}</p>`:''}${meta.formed_year?`<p>سنة التأسيس: <b>${esc(meta.formed_year)}</b></p>`:''}${(hub.top_scorers||[]).length?`<h4>الهدافون (من البيانات المخزنة)</h4>${hub.top_scorers.map(x=>`<div class="match-event"><span>${esc(x.player)}</span><b>${esc(x.goals)}</b></div>`).join('')}`:''}<small>${esc(hub.stats_scope||'')}</small>`;
   const squad=(hub.squad||[]).length?`<div class="hub-squad">${hub.squad.map(p=>`<div class="hub-player"><b>${p.number?esc(p.number)+' · ':''}${esc(p.name)}</b><span>${esc(p.position||'—')}${p.nationality?' · '+esc(p.nationality):''}</span><small>${p.appearances!=null?esc(p.appearances)+' مشاركة · ':''}${esc(p.source||'')}</small></div>`).join('')}</div>`:`<p>${esc(hub.squad_note||'لا توجد بيانات تشكيلة مخزنة لهذا النادي بعد.')}</p>`;
   const fixtures=(hub.fixtures||[]).length?hub.fixtures.map(hubMatchRow).join(''):'<p>لا توجد مباريات قادمة مخزنة.</p>';
   const results=(hub.results||[]).length?hub.results.map(hubMatchRow).join(''):'<p>لا توجد نتائج مخزنة.</p>';
   hubContent.innerHTML=`<div class="profile-head"><div><div class="eyebrow">CLUB HUB</div><h3>${team.logo?`<img class="team-logo" src="${esc(team.logo)}" alt="" loading="lazy" onerror="this.remove()">`:''}${esc(teamName(team.name))}</h3><small>${esc(team.country||'')}${(hub.sources||[]).length?' · المصادر: '+hub.sources.map(esc).join(', '):''}${hub.generated_at?' · '+esc(t('generatedWord'))+': '+esc(new Date(hub.generated_at*1000).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):''}</small></div><button type="button" id="club-hub-close">إغلاق</button></div><div class="hub-tabs" role="tablist"><button type="button" class="hub-tab is-active" data-hub-tab="overview">نظرة عامة</button><button type="button" class="hub-tab" data-hub-tab="squad">التشكيلة</button><button type="button" class="hub-tab" data-hub-tab="fixtures">المباريات القادمة</button><button type="button" class="hub-tab" data-hub-tab="results">النتائج</button></div><div class="hub-panel" data-hub-panel="overview">${overview}</div><div class="hub-panel" data-hub-panel="squad" hidden>${squad}</div><div class="hub-panel" data-hub-panel="fixtures" hidden>${fixtures}</div><div class="hub-panel" data-hub-panel="results" hidden>${results}</div>`;
   document.querySelector('#club-hub-close')?.addEventListener('click',()=>{hubSection.hidden=true;hubContent.innerHTML='';});
   hubContent.querySelectorAll('[data-hub-tab]').forEach(btn=>btn.addEventListener('click',()=>{
    hubContent.querySelectorAll('[data-hub-tab]').forEach(b=>b.classList.toggle('is-active',b===btn));
    hubContent.querySelectorAll('[data-hub-panel]').forEach(p=>{p.hidden=p.dataset.hubPanel!==btn.dataset.hubTab;});
   }));
  }catch(error){hubContent.innerHTML=errorStateHtml(t('hubError')+' '+error.message,'hub');}
 }
 document.addEventListener('click',event=>{
  const link=event.target.closest('[data-team-hub]');
  if(!link)return;
  event.preventDefault();event.stopPropagation();
  openTeamHub(link.dataset.teamHub);
 },true);
})();
