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
const select=document.querySelector('#language');langs.forEach(l=>{let o=document.createElement('option');o.value=l;o.textContent=names[l];select.append(o)});
function setLang(l){if(!langs.includes(l))l='en';localStorage.setItem('kooora-lang',l);select.value=l;document.documentElement.lang=l;document.documentElement.dir=l==='ar'?'rtl':'ltr';const d=dict[l]||dict.en;document.querySelectorAll('[data-i]').forEach(e=>{const v=d[e.dataset.i];if(v)e.innerHTML=v;});}
const saved=localStorage.getItem('kooora-lang');const detected=navigator.languages?.map(x=>x.toLowerCase()).find(x=>langs.some(l=>x===l.toLowerCase()||x.startsWith(l.toLowerCase()+'-')));setLang(saved||detected||'en');select.addEventListener('change',()=>setLang(select.value));
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function label(s){return ({NS:'Not started',FT:'Full time',HT:'Half time','1H':'1st half','2H':'2nd half',LIVE:'Live'})[s]||s;}
function statusClass(m){const s=String(m.status||'').toLowerCase().replace(/[^a-z0-9]+/g,'-');const live=['1h','2h','ht','et','live'].includes(s)?' is-live':'';return 'st-'+s+live+(m.demo?' is-demo':'');}
function render(data){const cards=document.querySelector('#cards');cards.innerHTML=data.items.map(m=>`<article class="card ${statusClass(m)}"><div class="card-top"><span>${esc(m.league)} · ${esc(m.country||'')}</span><span class="badge">${m.demo?'DEMO':esc(label(m.status))}</span></div><div class="teams"><span class="team">${m.home_logo?`<img class="team-logo" src="${esc(m.home_logo)}" alt="" loading="lazy" onerror="this.remove()">`:''}${esc(m.home)}</span><span class="score">${m.home_score??'–'} : ${m.away_score??'–'}</span><span class="team">${esc(m.away)}${m.away_logo?`<img class="team-logo" src="${esc(m.away_logo)}" alt="" loading="lazy" onerror="this.remove()">`:''}</span></div><div class="meta">${esc(label(m.status))}${m.minute!=null?' · '+esc(m.minute)+"′":''} · ${m.kickoff?new Date(m.kickoff).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'}):'—'}</div><button type="button" class="match-open" data-match-id="${esc(m.id)}">Match centre · H2H</button></article>`).join('')||'<p>No matches returned by provider.</p>';document.querySelector('#state').textContent=`${data.items.length} matches · Source: ${data.source}`;document.querySelector('#league-list').innerHTML=[...new Set(data.items.map(x=>x.league))].map(x=>`<span>${esc(x)}</span>`).join('');}
// Public match-list cache: instant repeat visits, bounded storage, and graceful offline fallback.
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
async function load(options={}){
 if(matchLoadInFlight)return matchLoadInFlight;
 const state=document.querySelector('#state'),cached=readMatchCache();
 if(cached&&!options.force&&Date.now()-cached.saved_at<=MATCH_CACHE_MAX_AGE){render(cached.data);state.textContent+=' · Cached';}
 else if(!cached){state.textContent='Loading match data…';const cardsEl=document.querySelector('#cards');if(cardsEl&&!cardsEl.children.length)cardsEl.innerHTML='<article class="card skeleton" aria-hidden="true"><div class="skel-line w40"></div><div class="skel-line w80"></div><div class="skel-line w60"></div></article>'.repeat(3);}
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),9000);
 matchLoadInFlight=(async()=>{
  try{
   const response=await fetch('/api/matches?limit=100',{signal:controller.signal,cache:'no-store'});
   if(!response.ok)throw Error('API '+response.status);
   const data=await response.json();
   if(!Array.isArray(data.items))throw Error('Invalid match response');
   render(data);writeMatchCache(data);lastMatchFetchAt=Date.now();
   state.textContent=`${data.items.length} matches · Source: ${data.source}`;
  }catch(error){
   if(cached){render(cached.data);const age=Math.max(0,Math.round((Date.now()-cached.saved_at)/60000));state.textContent=`Showing saved matches · ${age} min old · ${navigator.onLine?'Refresh failed':'Offline'}`;}
   else{state.textContent='Unable to load matches: '+(error.name==='AbortError'?'Request timed out':error.message);const cardsEl=document.querySelector('#cards');if(cardsEl&&cardsEl.querySelector('.skeleton'))cardsEl.innerHTML='';}
  }finally{clearTimeout(timeout);matchLoadInFlight=null;}
 })();
 return matchLoadInFlight;
}
document.querySelector('#refresh').addEventListener('click',()=>load({force:true}));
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
document.querySelector('#cards').addEventListener('click',async event=>{const button=event.target.closest('[data-match-id]');if(!button)return;const id=button.dataset.matchId;matchDetail.hidden=false;matchDetail.textContent='Loading match centre and stored head-to-head history…';try{const [matchResponse,h2hResponse,centerResponse]=await Promise.all([fetch('/api/matches/'+encodeURIComponent(id)),fetch('/api/matches/'+encodeURIComponent(id)+'/h2h'),fetch('/api/matches/'+encodeURIComponent(id)+'/center')]);const [matchData,h2h,center]=await Promise.all([matchResponse.json(),h2hResponse.json(),centerResponse.json()]);if(!matchResponse.ok||!h2hResponse.ok||!centerResponse.ok)throw Error(matchData.error||h2h.error||center.error||'Match centre unavailable');const m=matchData.item;const timeline=center.timeline||m.events||[];matchDetail.innerHTML=`<div class="match-detail-head"><div><div class="eyebrow">MATCH CENTRE</div><h3>${m.home_logo?`<img class=\"team-logo\" src=\"${esc(m.home_logo)}\" alt=\"\" loading=\"lazy\" onerror=\"this.remove()\">`:''}${esc(m.home)} <b>${m.home_score??'–'} : ${m.away_score??'–'}</b> ${esc(m.away)}${m.away_logo?`<img class=\"team-logo\" src=\"${esc(m.away_logo)}\" alt=\"\" loading=\"lazy\" onerror=\"this.remove()\">`:''}</h3><small>${esc(m.league)} · ${esc(m.status)} · ${esc(m.kickoff||'')}${center.venue?` · ${esc(center.venue.name||'')}`:''}</small></div><button type="button" id="match-detail-close">Close</button></div><div class="match-detail-grid"><section><h4>Match events</h4>${timeline.length?timeline.map(e=>`<div class="match-event"><b>${e.minute==null?'—':esc(e.minute)+"′"}</b><span>${esc(e.type)} · ${esc(e.player||'')}${e.assist?` · Assist: ${esc(e.assist)}`:''}</span><small>${esc(e.team||'')}</small></div>`).join(''):'<p>No stored event data for this match.</p>'}</section><section><h4>Head-to-head</h4><p class="h2h-score"><b>${esc(h2h.summary.home_team_wins)}</b> wins · <b>${esc(h2h.summary.draws)}</b> draws · <b>${esc(h2h.summary.away_team_wins)}</b> wins</p><small>${esc(h2h.completed_matches)} completed results in a sample of ${esc(h2h.sample_size)} stored matches.</small>${h2h.recent.length?h2h.recent.map(x=>`<div class="match-event"><span>${esc(x.home)} <b>${x.home_score??'–'} : ${x.away_score??'–'}</b> ${esc(x.away)}</span><small>${esc(x.kickoff||'')} · ${esc(x.status)}</small></div>`).join(''):'<p>No earlier meetings are stored.</p>'}<small>${esc(h2h.note)}</small></section></div><div class="match-detail-grid"><section><h4>Lineups & formations</h4>${center.lineups?.length?center.lineups.map(x=>`<div class="detail-source"><b>${esc(x.team)}</b> · ${esc(x.formation||'Formation not supplied')} · ${esc(x.source)}<div>${(x.players||[]).map(p=>`<button type="button" class="player-link" data-player-link data-player="${esc(p.name||'')}" data-team="${esc(x.team||'')}">${esc(p.number??'')} ${esc(p.name||'Unknown')}</button> (${esc(p.position||p.role||'—')})`).join(' · ')||'No player list supplied'}</div></div>`).join(''):'<p>No verified lineups imported.</p>'}</section><section><h4>Team statistics</h4>${center.statistics?.length?center.statistics.map(x=>`<div class="detail-source"><b>${esc(x.team)}</b> · ${esc(x.source)}<div>${(x.statistics||[]).map(v=>`${esc(v.type)}: ${esc(v.value)}`).join(' · ')||'No statistics supplied'}</div></div>`).join(''):'<p>No verified team statistics imported.</p>'}</section><section><h4>Shot map</h4>${center.shot_map?.length?center.shot_map.map(x=>`<div class="match-event">${esc(x.minute??'—')}′ · ${esc(x.player||'Unknown')} · ${esc(x.outcome)} · (${esc(x.x)}, ${esc(x.y)})</div>`).join(''):'<p>No shot coordinates supplied by the data source.</p>'}</section><section><h4>Player ratings</h4>${center.player_ratings?.length?center.player_ratings.map(x=>`<div class="match-event">${esc(x.player||x.name||'Player')} · ${esc(x.rating)} <small>${esc(x.source)}</small></div>`).join(''):'<p>No verified player ratings imported.</p>'}</section></div><small>${esc(center.note)}</small>`;loadMatchAnalytics(id);}catch(error){matchDetail.textContent=error.message;}});
matchDetail.addEventListener('click',event=>{if(event.target.id==='match-detail-close')matchDetail.hidden=true;});
const calendarForm=document.querySelector('#calendar-form'),calendarFrom=document.querySelector('#calendar-from'),calendarTo=document.querySelector('#calendar-to');
const localToday=new Date(),localDate=new Date(localToday.getTime()-localToday.getTimezoneOffset()*60000).toISOString().slice(0,10);calendarFrom.value=localDate;calendarTo.value=localDate;
calendarForm.addEventListener('submit',async event=>{event.preventDefault();const target=document.querySelector('#calendar-results');target.textContent='Loading fixtures…';try{const query=new URLSearchParams({from:calendarFrom.value,to:calendarTo.value});const response=await fetch('/api/calendar?'+query);const data=await response.json();if(!response.ok)throw Error(data.error||'Calendar unavailable');target.innerHTML=data.days.length?data.days.map(day=>`<section class="calendar-day"><h3>${esc(new Date(day.date+'T12:00:00').toLocaleDateString(document.documentElement.lang,{weekday:'long',year:'numeric',month:'long',day:'numeric'}))}</h3>${day.matches.map(m=>`<article class="calendar-match"><span>${esc(m.league)}</span><b>${esc(m.home)} ${m.home_score??'–'} : ${m.away_score??'–'} ${esc(m.away)}</b><small>${esc(m.kickoff||'')} · ${esc(label(m.status))}${m.demo?' · DEMO':''}</small></article>`).join('')}</section>`).join(''):'No fixtures stored in this date range.';}catch(error){target.textContent=error.message;}});
// Server-Sent Events provide push updates with automatic browser reconnection.
if('EventSource' in window){const stream=new EventSource('/api/stream');stream.addEventListener('matches',e=>{try{render(JSON.parse(e.data));}catch(_){}});stream.onerror=()=>{document.querySelector('#state').textContent='Live update connection interrupted; reconnecting…';};}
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
 personalized.innerHTML=personal.items.length?personal.items.map(m=>`<article class="fan-item"><strong>${esc(m.home)} vs ${esc(m.away)}</strong><span>${esc(m.league||'')}</span><small>${esc(m.kickoff||'')} · ${esc(m.status||'')}</small></article>`).join(''):'No matching fixtures in the currently stored catalogue.';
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
 if(!('Notification' in window)){fanMessage('This browser does not support notifications.');return;}
 const permission=await Notification.requestPermission();
 if(permission!=='granted'){fanMessage('Browser notifications were not enabled.');return;}
 try{
  const config=await fetch('/api/push/config').then(r=>r.json());
  if(config.vapid_configured&&'serviceWorker' in navigator&&'PushManager' in window){
   const registration=await navigator.serviceWorker.ready;
   let subscription=await registration.pushManager.getSubscription();
   if(!subscription)subscription=await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:decodeVapidKey(config.vapid_public_key)});
   const saved=await fanFetch('/api/push/subscribe',{method:'POST',body:JSON.stringify({subscription:subscription.toJSON()})});
   if(!saved.ok){const error=await saved.json();throw Error(error.error||'Could not save push subscription');}
   fanMessage('Push subscription saved. Delivery still requires the server VAPID sender to be configured.');
  }else{
   fanMessage('Browser alerts enabled while KOOORA PRO is open. Background push needs VAPID sender configuration.');
  }
  pollFanNotifications();
 }catch(error){fanMessage(error.message);}
});
let lastFanNotificationPoll=0;
setInterval(()=>{const interval=localStorage.getItem('kooora-data-saver')==='1'?120000:30000;const now=Date.now();if(now-lastFanNotificationPoll>=interval){lastFanNotificationPoll=now;pollFanNotifications();}},10000);

// Public catalogue and statistics browser. Every profile is built from stored records;
// standings and scorers are explicitly labelled as local data, not live-provider claims.
const directoryResults=document.querySelector('#directory-results');
async function searchDirectory(){if(!directoryResults)return;directoryResults.textContent='Loading catalogue…';const type=document.querySelector('#directory-type').value,query=document.querySelector('#directory-query').value.trim();try{const response=await fetch(`/api/catalog/${type}?q=${encodeURIComponent(query)}&limit=50`);const data=await response.json();if(!response.ok)throw Error(data.error||'Catalogue request failed');directoryResults.innerHTML=data.items.length?data.items.map(item=>`<button class="directory-card" type="button" data-profile-type="${type}" data-profile-id="${esc(item.id)}"><strong>${esc(item.name)}</strong><small>${esc(item.country||item.kind||'Stored catalogue')}</small></button>`).join(''):'No matching imported catalogue records.';}catch(error){directoryResults.textContent=error.message;}}
document.querySelector('#directory-search')?.addEventListener('click',searchDirectory);
document.querySelector('#directory-query')?.addEventListener('keydown',event=>{if(event.key==='Enter')searchDirectory();});
document.querySelector('#directory-type')?.addEventListener('change',searchDirectory);
directoryResults?.addEventListener('click',async event=>{const card=event.target.closest('[data-profile-id]');if(!card)return;const target=document.querySelector('#profile-detail');target.hidden=false;target.textContent='Loading profile…';try{const response=await fetch(`/api/catalog/${card.dataset.profileType}/${encodeURIComponent(card.dataset.profileId)}`);const data=await response.json();if(!response.ok)throw Error(data.error||'Profile unavailable');const item=data.item;const matches=item.matches||[];target.innerHTML=`<div class="profile-head"><div><div class="eyebrow">${esc(item.entity_type||card.dataset.profileType.slice(0,-1))} PROFILE</div><h3>${esc(item.name)}</h3><small>${esc(item.data_status||'stored')} · ${item.sources?.length||0} source records</small></div><button type="button" id="profile-close">Close</button></div>${item.recorded_goals!==undefined?`<p>Recorded goals: <strong>${esc(item.recorded_goals)}</strong></p><small>${esc(item.statistics_note)}</small>`:''}${item.sources?.length?`<p>Sources: ${item.sources.map(x=>esc(x.source)).join(', ')}</p>`:'<p>No linked source provenance is recorded for this profile.</p>'}${matches.length?`<h4>Stored matches</h4><div class="profile-matches">${matches.map(m=>`<div>${esc(m.home)} <b>${m.home_score??'–'} : ${m.away_score??'–'}</b> ${esc(m.away)} <small>${esc(m.status)}</small></div>`).join('')}</div>`:''}`;}catch(error){target.textContent=error.message;}});
document.querySelector('#profile-detail')?.addEventListener('click',event=>{if(event.target.id==='profile-close')event.currentTarget.hidden=true;});
async function loadMatchAnalytics(id){const box=document.querySelector('#match-analytics');if(!box)return;try{const r=await fetch('/api/analytics/match?match='+encodeURIComponent(id));if(!r.ok){box.hidden=true;box.innerHTML='';return;}const d=await r.json();box.innerHTML=`<div class="match-detail-head"><div><div class="eyebrow">MATCH ANALYTICS · PERSISTED DATA ONLY</div><h3>${esc(d.home)} vs ${esc(d.away)}</h3></div><button type="button" id="analytics-close">Close</button></div>${d.xg&&d.xg.home&&d.xg.away?`<p><b>${esc(d.home)}</b> est. xG <b>${esc(d.xg.home.estimate)}</b> (scored ${esc(d.xg.home.goals??'–')}) · <b>${esc(d.away)}</b> est. xG <b>${esc(d.xg.away.estimate)}</b> (scored ${esc(d.xg.away.goals??'–')})<br><small>${esc(d.xg.label)} · model ${esc(d.xg.model)} · backtest MAE ${esc(d.xg.fit?.mae)} on ${esc(d.xg.fit?.team_matches)} team-matches — full model card: docs/XG_MODEL.md</small></p>`:''}${(d.comparison||[]).map(row=>{const t=(row.home||0)+(row.away||0)||1;return `<div class="cmp-row"><div class="cmp-bar home"><span style="width:${Math.round((row.home||0)/t*100)}%"></span></div><div class="cmp-label"><b>${esc(row.home??'–')}</b> ${esc(row.label)} <b>${esc(row.away??'–')}</b></div><div class="cmp-bar away"><span style="width:${Math.round((row.away||0)/t*100)}%"></span></div></div>`;}).join('')}${(d.timeline||[]).length?`<div class="tl-wrap"><div class="tl-strip">${d.timeline.map(e=>{const cls=e.type==='goal'||e.type==='penalty_goal'?'tl-goal':e.type==='yellow_card'?'tl-yellow':e.type==='red_card'?'tl-red':e.type==='substitution'?'tl-sub':'tl-other';const left=e.minute==null?1:Math.min(98,Math.max(1,e.minute/90*100));return `<span class="tl-dot ${cls}" style="left:${left}%" title="${esc(e.minute??'–')}′ ${esc(e.type)} — ${esc(e.player||'')} (${esc(e.team||'')})"></span>`;}).join('')}</div><small>Timeline: real recorded events only (green goals · yellow/red cards · grey substitutions). ${esc(d.unavailable?.shot_map||'')} ${esc(d.unavailable?.momentum||'')}</small></div>`:''}`;box.hidden=false;document.querySelector('#analytics-close')?.addEventListener('click',()=>{box.hidden=true;box.innerHTML='';});try{const br=await fetch('/api/broadcast/match?match='+encodeURIComponent(id)+'&region=MENA');if(br.ok){const bd=await br.json();if(bd.channels?.length||bd.commentator){const line=document.createElement('p');line.innerHTML=`<small>Broadcast guide (${esc(bd.region)}): <b>${esc((bd.channels||[]).join(', ')||'—')}</b>${bd.commentator?` · Commentator: <b>${esc(bd.commentator)}</b>`:''} · ${esc(bd.guide?.note||'')}</small>`;box.appendChild(line);}}}catch(error){/* guide is additive */}}catch(error){box.hidden=true;}}
document.addEventListener('click',event=>{if(event.target&&event.target.id==='match-detail-close'){const b=document.querySelector('#match-analytics');if(b){b.hidden=true;b.innerHTML='';}}});
async function loadPlayerProfile(name,team){const box=document.querySelector('#profile-detail');if(!box)return;box.hidden=false;box.innerHTML='Loading player profile…';box.scrollIntoView({behavior:'smooth',block:'nearest'});try{const r=await fetch('/api/players/profile?player='+encodeURIComponent(name)+(team?'&team='+encodeURIComponent(team):''));const d=await r.json();if(!r.ok)throw Error(d.error||'Profile unavailable');const t=d.totals||{};box.innerHTML=`<div class="match-detail-head"><div><div class="eyebrow">PLAYER PROFILE · ${esc(d.source||'')}</div><h3>${esc(d.player)}${d.number?` #${esc(d.number)}`:''}</h3><small>${esc(d.team||'')} · ${esc(d.position||'—')}</small></div><button type="button" id="player-profile-close">Close</button></div><p><b>${esc(t.appearances??0)}</b> appearances · <b>${esc(t.starts??0)}</b> starts · <b>${esc(t.goals??0)}</b> goals · <b>${esc(t.assists??0)}</b> assists · <b>${esc(t.yellow_cards??0)}</b> yellow · <b>${esc(t.red_cards??0)}</b> red</p>${(d.history||[]).slice(0,10).map(h=>`<div class="match-event"><span>${esc(h.home||'')} <b>${h.home_score??'–'} : ${h.away_score??'–'}</b> ${esc(h.away||'')}</span><small>${esc(h.league||'')} · ${esc(h.role||'')}${h.rating?` · ★ ${esc(h.rating)} (model v1.0)`:''}${(h.events||[]).map(e=>` · ${esc(e.type)}${e.minute==null?'':' '+esc(e.minute)+'′'}`).join('')}</small></div>`).join('')}<small>Player data persisted for ${esc(d.coverage?.matches_with_player_data??'—')} of ${esc(d.coverage?.finished_matches??'—')} finished matches. Not supplied by this source: ${esc((d.unavailable||[]).join('; '))}</small>`;document.querySelector('#player-profile-close')?.addEventListener('click',()=>{box.hidden=true;box.innerHTML='';});}catch(error){box.textContent=error.message;}}
document.addEventListener('click',event=>{const button=event.target.closest('[data-player-link]');if(!button)return;loadPlayerProfile(button.dataset.player||'',button.dataset.team||'');});
async function loadPublicStats(){try{const [tableResponse,scorerResponse,assistResponse]=await Promise.all([fetch('/api/stats/standings'),fetch('/api/stats/top-scorers'),fetch('/api/stats/top-assists')]);const [table,scorers,assists]=await Promise.all([tableResponse.json(),scorerResponse.json(),assistResponse.json()]);if(!tableResponse.ok||!scorerResponse.ok)throw Error('Statistics unavailable');document.querySelector('#standings-results').innerHTML=table.items.length?`<small>Based on stored final results only</small><div class="table-scroll"><table><thead><tr><th>Club</th><th>P</th><th>GD</th><th>Pts</th></tr></thead><tbody>${table.items.map(x=>`<tr><td>${esc(x.team)}</td><td>${esc(x.played)}</td><td>${esc(x.gd)}</td><td><b>${esc(x.points)}</b></td></tr>`).join('')}</tbody></table></div>`:'No final match results stored.';document.querySelector('#scorers-results').innerHTML=scorers.items.length?`<small>Based on locally recorded goal events only</small>${scorers.items.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(x.team||'')}</small></span><b>${esc(x.goals)}</b></div>`).join('')}`:'No recorded goals available.';const assistsBox=document.querySelector('#assists-results');if(assistsBox)assistsBox.innerHTML=(assists.items||[]).length?`<small>Based on persisted goal events only</small>${assists.items.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(x.team||'')}</small></span><b>${esc(x.assists)}</b></div>`).join('')}`:'No recorded assists available.';loadRatingsPanels();loadBroadcastGuide();}catch(error){document.querySelector('#standings-results').textContent=error.message;document.querySelector('#scorers-results').textContent=error.message;}}
async function loadBroadcastGuide(){const box=document.querySelector('#broadcast-results');if(!box)return;try{const r=await fetch('/api/broadcast/guide?region=MENA');const d=await r.json();box.innerHTML=(d.entries||[]).length?`<small>${esc(d.guide?.note||'Editorial guide')}</small>${d.entries.map(e=>`<div class="scorer-row"><span>${esc(e.league)} <small>${esc(e.note||'')}</small></span><b>${esc((e.channels||[]).join(', '))}</b></div>`).join('')}`:'No guide entries yet.';}catch(error){box.textContent='Guide unavailable.';}}
async function loadRatingsPanels(){try{const [seasonResponse,totwResponse]=await Promise.all([fetch('/api/ratings/season?limit=10'),fetch('/api/ratings/team-of-the-week')]);const [season,totw]=await Promise.all([seasonResponse.json(),totwResponse.json()]);const ratedBox=document.querySelector('#rated-results');if(ratedBox)ratedBox.innerHTML=(season.items||[]).length?`<small>Average of match ratings · appearances shown · model v${esc(season.methodology_version||'1.0')}</small>${season.items.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(x.team||'')} · ${esc(x.appearances)} apps</small></span><b>${esc(x.average_rating)}</b></div>`).join('')}`:'No ratings computed yet.';const totwBox=document.querySelector('#totw-results');if(totwBox)totwBox.innerHTML=(totw.players||[]).length?`<small>${esc(totw.window?.from||'')} → ${esc(totw.window?.to||'')} · best single-match rating</small>${totw.players.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(x.position_group)} · ${esc(x.team||'')}</small></span><b>${esc(x.rating)}</b></div>`).join('')}`:'No team of the week yet.';}catch(error){/* ratings panels are additive; leave placeholders */}}
searchDirectory();loadPublicStats();


// Scouting and squad intelligence. The API uses canonical identities and supplied
// statistics only; missing positions and lineup slots remain explicitly unclassified.
const scoutPlayers=document.querySelector('#scout-player-results');
async function searchScoutPlayers(){
 if(!scoutPlayers)return;
 scoutPlayers.textContent='Loading player profiles…';
 const query=document.querySelector('#scout-player-query').value.trim();
 const position=document.querySelector('#scout-position').value;
 try{
  const response=await fetch(`/api/scouting/players?q=${encodeURIComponent(query)}&position=${encodeURIComponent(position)}&limit=50`);
  const data=await response.json();if(!response.ok)throw Error(data.error||'Scouting search failed');
  scoutPlayers.innerHTML=data.items.length?`<small>${esc(data.count)} canonical player profiles · linked statistics only</small><div class="scout-player-grid">${data.items.map(p=>`<article class="scout-player"><strong>${esc(p.player)}</strong><span>${esc(p.position||'Position unavailable')} · ${esc(p.position_group)}</span><span>${esc(p.appearances)} apps · ${esc(p.goals)} G · ${esc(p.assists)} A</span><span>${p.contributions_per_90===null?'No per-90 sample':esc(p.contributions_per_90)+' contributions/90'}</span><button type="button" data-scout-similar="${esc(p.player_id)}">Compare similar players</button></article>`).join('')}</div>`:'No canonical player profiles match this search.';
 }catch(error){scoutPlayers.textContent=error.message;}
}
document.querySelector('#scout-search')?.addEventListener('click',searchScoutPlayers);
document.querySelector('#scout-player-query')?.addEventListener('keydown',e=>{if(e.key==='Enter')searchScoutPlayers();});
scoutPlayers?.addEventListener('click',async e=>{
 const button=e.target.closest('[data-scout-similar]');if(!button)return;
 const target=document.querySelector('#scout-similar-result');target.hidden=false;target.textContent='Finding same-position peers…';
 try{const response=await fetch(`/api/scouting/players/similar?player_id=${encodeURIComponent(button.dataset.scoutSimilar)}&limit=10`);const data=await response.json();if(!response.ok)throw Error(data.error||'Comparison unavailable');
 const item=data.item;target.innerHTML=`<h3>Similar players · ${esc(item.position_group)}</h3><p>${esc(item.note)}</p>${item.items.length?item.items.map(p=>`<div class="scout-row"><strong>${esc(p.player)}</strong><span>${esc(p.position||'')} · ${esc(p.contributions_per_90??'—')} contributions/90 · ${esc(p.appearances)} apps</span></div>`).join(''):'No same-position peers with imported canonical profiles.'}`;
 }catch(error){target.textContent=error.message;}
});
document.querySelector('#scout-team-load')?.addEventListener('click',async()=>{
 const teamId=document.querySelector('#scout-team-id').value.trim(),formation=document.querySelector('#scout-formation').value;
 const target=document.querySelector('#scout-team-report'),recommend=document.querySelector('#scout-recommendations');
 if(!teamId){target.textContent='Enter a canonical team ID.';return;}
 target.textContent='Analysing squad…';recommend.textContent='';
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
 }catch(error){target.textContent=error.message;recommend.textContent='';}
});

// League news from the live provider (Iteration 49). When the provider is
// off the endpoint reports itself unavailable and the section says so.
const newsList=document.querySelector('#news-list'),newsState=document.querySelector('#news-state');
async function loadNews(){
 if(!newsList)return;
 try{
  const response=await fetch('/api/news?limit=12'); const data=await response.json();
  const items=Array.isArray(data.items)?data.items:[];
  if(!items.length){newsState.textContent=data.note||'News is unavailable right now.';newsList.innerHTML='';return;}
  newsState.textContent=`${items.length} stories · Source: ${data.source}`;
  newsList.innerHTML=items.map(a=>a.kind==='report'?`<article class="news-card"><div class="news-body"><small><span class="live">${esc(a.label||'تقرير كووورة برو')}</span> · ${esc(a.league||'')}${a.published?' · '+esc(new Date(a.published).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):''}</small><h3><a href="${esc(a.link)}">${esc(a.headline)}</a></h3><p>${esc(a.description||'')}</p></div></article>`:`<article class="news-card">${a.image?`<img class="news-img" src="${esc(a.image)}" alt="" loading="lazy" onerror="this.remove()">`:''}<div class="news-body"><small>${esc(a.league||'')}${a.published?' · '+esc(new Date(a.published).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):''}</small><h3>${a.link?`<a href="${esc(a.link)}" target="_blank" rel="noopener">${esc(a.headline)}</a>`:esc(a.headline)}</h3><p>${esc(a.description||'')}</p></div></article>`).join('');
 }catch(_error){newsState.textContent='News is unavailable right now.';}
}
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
 }catch(error){predictionResult.textContent=error.message;}
});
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
 }catch(error){target.textContent=error.message;}
});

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
})();
