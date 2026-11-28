/* KOOORA PRO — Stage 4 match centre. Lazily loaded by openMatchDetail()
   in app.js the first time a match is opened (never part of the initial
   payload; see packages/config/performance-budget.json). Renders the
   #match-detail overlay as a tabbed experience from the same real
   endpoints the old inline centre used — /api/matches/{id},
   /api/matches/{id}/center, /api/matches/{id}/h2h — plus two lazy tabs
   fed by /api/stats/standings (this fixture's league) and /api/news
   (published KOOORA PRO reports carry a match_id; provider headlines do
   not, so only reports can appear). Every tab whose payload is absent
   renders an honest empty state: nothing is inferred or invented. */
Object.assign(dict.en,{mdOverview:'Overview',mdTable:'League table',mdKeyEvents:'Key events',mdStarters:'Starting XI',mdBench:'Substitutes',mdSquadList:'Squad list',mdSubOn:'On',mdSubOff:'Off',evGoal:'Goal',evPenaltyGoal:'Penalty goal',evOwnGoal:'Own goal',evPenaltyMissed:'Penalty missed',evYellow:'Yellow card',evRed:'Red card',evSub:'Substitution',statPossession:'Possession',statShots:'Shots',statShotsOnTarget:'Shots on target',statShotsOffTarget:'Shots off target',statCorners:'Corners',statFouls:'Fouls',statOffsides:'Offsides',statPasses:'Passes',statAccuratePasses:'Accurate passes',statSaves:'Saves',statYellowCards:'Yellow cards',statRedCards:'Red cards',statBlockedShots:'Blocked shots',statFreeKicks:'Free kicks',mdVenue:'Venue',mdAttendance:'Attendance',mdTableEmpty:'No league table could be matched to this fixture yet.',mdNewsEmpty:'No published KOOORA PRO report for this match yet.',mdNewsNote:'Only KOOORA PRO match reports are linked to a specific fixture; provider headlines are not.',mdChatBtn:'Join the match chat',mdPosOf:'{team} are {pos}',mdOrdinalSuffix:'th',mdClub:'Club'});
Object.assign(dict.ar,{mdOverview:'نظرة عامة',mdTable:'ترتيب الدوري',mdKeyEvents:'أبرز الأحداث',mdStarters:'التشكيلة الأساسية',mdBench:'البدلاء',mdSquadList:'قائمة اللاعبين',mdSubOn:'دخل',mdSubOff:'خرج',evGoal:'هدف',evPenaltyGoal:'هدف من ركلة جزاء',evOwnGoal:'هدف عكسي',evPenaltyMissed:'ركلة جزاء مهدرة',evYellow:'بطاقة صفراء',evRed:'بطاقة حمراء',evSub:'تبديل',statPossession:'الاستحواذ',statShots:'التسديدات',statShotsOnTarget:'تسديدات على المرمى',statShotsOffTarget:'تسديدات خارج المرمى',statCorners:'الركنيات',statFouls:'الأخطاء',statOffsides:'التسلل',statPasses:'التمريرات',statAccuratePasses:'التمريرات الصحيحة',statSaves:'التصديات',statYellowCards:'البطاقات الصفراء',statRedCards:'البطاقات الحمراء',statBlockedShots:'تسديدات مُعترضة',statFreeKicks:'الركلات الحرة',mdVenue:'الملعب',mdAttendance:'الحضور الجماهيري',mdTableEmpty:'لا يمكن مطابقة جدول ترتيب مع هذه المباراة بعد.',mdNewsEmpty:'لا يوجد تقرير منشور من كووورة برو لهذه المباراة بعد.',mdNewsNote:'ترتبط تقارير كووورة برو فقط بمباراة محددة؛ عناوين المزود ليست مرتبطة بمباريات.',mdChatBtn:'انضم إلى دردشة المباراة',mdPosOf:'{team} في المركز {pos}',mdOrdinalSuffix:'',mdClub:'النادي'});
const matchView={id:'',match:null,h2h:null,center:null,tab:'overview',standings:null,standingsErr:false,news:null,newsErr:false};
const MD_TABS=[['overview','mdOverview'],['events','eventsTitle'],['lineups','lineupsTitle'],['stats','statsTitle'],['h2h','h2hTitle'],['table','mdTable'],['ratings','ratingsTitle'],['news','news']];
const EV_ICONS={goal:'⚽',penalty_goal:'⚽',own_goal:'⚽',penalty_missed:'✕',yellow_card:'🟨',red_card:'🟥',substitution:'🔄'};
const EV_LABELS={goal:'evGoal',penalty_goal:'evPenaltyGoal',own_goal:'evOwnGoal',penalty_missed:'evPenaltyMissed',yellow_card:'evYellow',red_card:'evRed',substitution:'evSub'};
const STAT_LABELS={possessionpct:'statPossession',possession:'statPossession',totalshots:'statShots',shotsontarget:'statShotsOnTarget',shotsofftarget:'statShotsOffTarget',woncorners:'statCorners',corners:'statCorners',foulscommitted:'statFouls',fouls:'statFouls',offsides:'statOffsides',totalpasses:'statPasses',accuratepasses:'statAccuratePasses',saves:'statSaves',goalkeepersaves:'statSaves',yellowcards:'statYellowCards',redcards:'statRedCards',blockedshots:'statBlockedShots',freekicks:'statFreeKicks'};
function mdLocale(){return currentLang==='ar'?'ar':(document.documentElement.lang||'en');}
function mdType(e){return String((e&&e.type)||'').toLowerCase().replace(/[\s-]+/g,'_');}
function mdIsKey(e){return ['goal','penalty_goal','own_goal','penalty_missed','yellow_card','red_card','substitution'].includes(mdType(e));}
function mdPlayerBtn(name,team){if(!name)return ''/* no name supplied */;return `<button type="button" class="player-link" data-player-link data-player="${esc(name)}" data-team="${esc(team||'')}">${esc(name)}</button>`;}
function mdEventRow(e){
 const type=mdType(e);const icon=EV_ICONS[type]||'•';const labelKey=EV_LABELS[type];
 let main='';
 if(type==='substitution'){
  const on=e.player_on||e.player||'',off=e.player_off||'';
  main=`${esc(labelKey?t(labelKey):e.type)}${on?` · <span class="sub-on">↗ ${esc(t('mdSubOn'))}</span> ${mdPlayerBtn(on,e.team)}`:''}${off?` · <span class="sub-off">↘ ${esc(t('mdSubOff'))}</span> ${mdPlayerBtn(off,e.team)}`:''}`;
 }else{
  main=`${esc(labelKey?t(labelKey):(e.type||''))}${e.player?` · ${mdPlayerBtn(e.player,e.team)}`:''}${e.assist?` · ${esc(t('assistWord'))}: ${esc(e.assist)}`:''}`;
 }
 return `<div class="match-event"><b>${e.minute==null?'—':esc(e.minute)+'′'}</b><span class="evt-icon" aria-hidden="true">${icon}</span><span class="evt-main">${main}${e.detail?`<br><small>${esc(e.detail)}</small>`:''}</span><small>${esc(teamName(e.team||''))}</small></div>`;
}
function mdHeaderHtml(){
 const m=matchView.match,c=matchView.center||{};
 const live=isLiveMatch(m),fin=isFinishedMatch(m);
 const score=(m.home_score==null&&m.away_score==null&&!fin)?'– : –':`${m.home_score??'–'} : ${m.away_score??'–'}`;
 const when=m.kickoff?new Date(m.kickoff).toLocaleString(mdLocale(),{dateStyle:'medium',timeStyle:'short'}):'';
 const status=live&&m.minute!=null?`${esc(label(m.status))} · ${esc(m.minute)}′`:esc(label(m.status));
 const facts=[`<span class="chip">${esc(leagueName(m))}</span>`,when?`<span class="chip">🕐 ${esc(when)}</span>`:'',c.venue&&c.venue.name?`<span class="chip">📍 ${esc(t('mdVenue'))}: ${esc(c.venue.name)}${c.venue.city?' · '+esc(c.venue.city):''}</span>`:'',c.attendance?`<span class="chip">👥 ${esc(t('mdAttendance'))}: ${esc(Number(c.attendance).toLocaleString(mdLocale()))}</span>`:'',(m.referee||c.referee)?`<span class="chip">🧑‍⚖️ ${esc(m.referee||c.referee)}</span>`:''].join('');
 return `<div class="match-detail-head"><div><div class="eyebrow">${esc(t('mdTitle'))}${m.demo?' · '+esc(t('demoBadge')):''}</div></div><button type="button" id="match-detail-close">${esc(t('close'))}</button></div>`
 +`<div class="md-hero"><div class="md-team">${logoImg(m.home_logo,m.home)}<span>${esc(teamName(m.home))}</span></div><div class="md-centre"><div class="md-score">${esc(score)}</div><div class="md-status ${statusClass(m)}">${status}</div></div><div class="md-team">${logoImg(m.away_logo,m.away)}<span>${esc(teamName(m.away))}</span></div></div>`
 +`<div class="md-facts">${facts}</div>`
 +`<div class="md-actions"><button type="button" class="btn btn-ghost" data-mdchat="${esc(matchView.id)}">💬 ${esc(t('mdChatBtn'))}</button></div>`;
}
function mdTabsHtml(){
 return `<div class="tabs md-tabs" role="tablist" aria-label="${esc(t('mdTitle'))}">${MD_TABS.map(([key,labelKey])=>`<button type="button" class="tab${matchView.tab===key?' is-active':''}" role="tab" aria-selected="${matchView.tab===key?'true':'false'}" data-mdtab="${key}">${esc(t(labelKey))}</button>`).join('')}</div>`;
}
function mdOverviewHtml(){
 const c=matchView.center||{};const timeline=c.timeline||matchView.match.events||[];
 const key=timeline.filter(mdIsKey).slice(0,10);
 let html=`<section><h4>${esc(t('mdKeyEvents'))}</h4>${key.length?key.map(mdEventRow).join(''):`<p>${esc(t('noEvents'))}</p>`}</section>`;
 const h=matchView.h2h;
 if(h&&h.summary)html+=`<section><h4>${esc(t('h2hTitle'))}</h4><p class="h2h-score"><b>${esc(h.summary.home_team_wins)}</b> ${esc(t('winsWord'))} · <b>${esc(h.summary.draws)}</b> ${esc(t('drawsWord'))} · <b>${esc(h.summary.away_team_wins)}</b> ${esc(t('winsWord'))}</p><small>${esc(t('h2hSample').replace('{a}',esc(h.completed_matches)).replace('{b}',esc(h.sample_size)))}</small></section>`;
 if((c.shot_map||[]).length)html+=`<section><h4>${esc(t('shotMapTitle'))}</h4>${c.shot_map.map(x=>`<div class="match-event"><span>${esc(x.minute??'—')}′ · ${esc(x.player||t('unknownName'))} · ${esc(x.outcome)} · (${esc(x.x)}, ${esc(x.y)})</span><small>${esc(teamName(x.team||''))}</small></div>`).join('')}</section>`;
 if(c.note)html+=`<small>${esc(c.note)}</small>`;
 return html;
}
function mdEventsHtml(){
 const c=matchView.center||{};const timeline=c.timeline||matchView.match.events||[];
 return `<section><h4>${esc(t('eventsTitle'))}</h4>${timeline.length?timeline.map(mdEventRow).join(''):`<div class="empty-state"><p>${esc(t('noEvents'))}</p></div>`}</section>`;
}
function mdPlayerRow(p,team){
 const flags=[p.subbed_in?`<span class="sub-flag sub-on" title="${esc(t('mdSubOn'))}">↗</span>`:'',p.subbed_out?`<span class="sub-flag sub-off" title="${esc(t('mdSubOff'))}">↘</span>`:''].join('');
 return `<div class="lineup-player"><span class="num">${esc(p.number??'')}</span>${mdPlayerBtn(p.name||'',team)||esc(t('unknownName'))}${flags}<span class="pos">${esc(p.position||p.role||'—')}</span></div>`;
}
function mdLineupsHtml(){
 const c=matchView.center||{};const lineups=c.lineups||[];
 if(!lineups.length)return `<section><h4>${esc(t('lineupsTitle'))}</h4><div class="empty-state"><p>${esc(t('noLineups'))}</p></div></section>`;
 const body=lineups.map(x=>{
  const players=x.players||[];
  const split=players.some(p=>typeof p.starter==='boolean');
  let inner='';
  if(split){
   const starters=players.filter(p=>p.starter),bench=players.filter(p=>!p.starter);
   inner=`<div class="lineup-cols"><div><h5>${esc(t('mdStarters'))}</h5><div class="lineup-list">${starters.map(p=>mdPlayerRow(p,x.team)).join('')||`<p>${esc(t('noPlayers'))}</p>`}</div></div><div><h5>${esc(t('mdBench'))}</h5><div class="lineup-list">${bench.map(p=>mdPlayerRow(p,x.team)).join('')||`<p>${esc(t('noPlayers'))}</p>`}</div></div></div>`;
  }else{
   inner=`<h5>${esc(t('mdSquadList'))}</h5><div class="lineup-list">${players.map(p=>mdPlayerRow(p,x.team)).join('')||`<p>${esc(t('noPlayers'))}</p>`}</div>`;
  }
  return `<div class="lineup-team"><div class="detail-source"><b>${esc(teamName(x.team))}</b> · ${esc(x.formation||t('formationNA'))} · ${esc(x.source||'')}</div>${inner}</div>`;
 }).join('');
 return `<section><h4>${esc(t('lineupsTitle'))}</h4>${body}</section>`;
}
function mdStatNum(v){const s=String(v??'').trim();if(!/^-?\d+(\.\d+)?%?$/.test(s))return null;const n=parseFloat(s);return isNaN(n)?null:n;}
function mdStatsHtml(){
 const c=matchView.center||{};const entries=c.statistics||[];
 if(!entries.length)return `<section><h4>${esc(t('statsTitle'))}</h4><div class="empty-state"><p>${esc(t('noTeamStats'))}</p></div></section>`;
 const byTeam=name=>entries.find(x=>mdNormName(x.team)===mdNormName(name));
 const home=byTeam(matchView.match.home),away=byTeam(matchView.match.away);
 let rows='';
 if(home&&away){
  const byKey=list=>{const map=new Map();for(const s of list||[]){const key=String(s.name||s.type||'').toLowerCase().replace(/[^a-z0-9]+/g,'');if(key&&!map.has(key))map.set(key,s);}return map;};
  const hm=byKey(home.statistics),am=byKey(away.statistics);
  const keys=[...hm.keys(),...[...am.keys()].filter(k=>!hm.has(k))];
  rows=keys.map(k=>{
   const hs=hm.get(k),as=am.get(k);const sample=hs||as;
   const labelKey=STAT_LABELS[k];const label=labelKey?t(labelKey):(sample.type||k);
   const hv=hs?hs.value:null,av=as?as.value:null;const hn=mdStatNum(hv),an=mdStatNum(av);
   if(hn!=null&&an!=null&&(hn+an)>0){const total=hn+an;return `<div class="cmp-row"><div class="cmp-bar home"><span style="width:${Math.round(hn/total*100)}%"></span></div><div class="cmp-label"><b>${esc(hv)}</b> ${esc(label)} <b>${esc(av)}</b></div><div class="cmp-bar away"><span style="width:${Math.round(an/total*100)}%"></span></div></div>`;}
   return `<div class="match-event"><b>${esc(hv??'–')}</b><span>${esc(label)}</span><b>${esc(av??'–')}</b></div>`;
  }).join('');
 }else{
  rows=entries.map(x=>`<div class="detail-source"><b>${esc(teamName(x.team))}</b> · ${esc(x.source||'')}<div>${(x.statistics||[]).map(v=>`${esc(v.type)}: ${esc(v.value)}`).join(' · ')||esc(t('noStatsSupplied'))}</div></div>`).join('');
 }
 return `<section><h4>${esc(t('statsTitle'))}</h4><div class="md-stat-head"><b>${esc(teamName(matchView.match.home))}</b><b>${esc(teamName(matchView.match.away))}</b></div>${rows}</section>`;
}
function mdH2hHtml(){
 const h=matchView.h2h;
 if(!h||!h.summary)return `<section><h4>${esc(t('h2hTitle'))}</h4><div class="empty-state"><p>${esc(t('noH2H'))}</p></div></section>`;
 return `<section><h4>${esc(t('h2hTitle'))}</h4><p class="h2h-score"><b>${esc(h.summary.home_team_wins)}</b> ${esc(t('winsWord'))} · <b>${esc(h.summary.draws)}</b> ${esc(t('drawsWord'))} · <b>${esc(h.summary.away_team_wins)}</b> ${esc(t('winsWord'))}</p><small>${esc(t('h2hSample').replace('{a}',esc(h.completed_matches)).replace('{b}',esc(h.sample_size)))}</small>${(h.recent||[]).length?h.recent.map(x=>`<div class="match-event"><span>${esc(teamName(x.home))} <b>${x.home_score??'–'} : ${x.away_score??'–'}</b> ${esc(teamName(x.away))}</span><small>${esc(x.kickoff||'')} · ${esc(label(x.status))}</small></div>`).join(''):`<p>${esc(t('noH2H'))}</p>`}<small>${esc(h.note||'')}</small></section>`;
}
function mdRatingsHtml(){
 const c=matchView.center||{};const ratings=c.player_ratings||[];
 return `<section><h4>${esc(t('ratingsTitle'))}</h4>${ratings.length?ratings.map(x=>`<div class="match-event"><span>${esc(x.player||x.name||t('playerFallback'))}</span><span><b>${esc(x.rating)}</b> <small>${esc(x.source||'')}</small></span></div>`).join(''):`<div class="empty-state"><p>${esc(t('noRatings'))}</p></div>`}</section>`;
}
function mdNormName(s){return String(s||'').trim().toLowerCase();}
function mdTableHtml(){
 if(matchView.standingsErr)return errorStateHtml('','matchTable');
 const d=matchView.standings;
 if(!d)return `<section><h4>${esc(t('mdTable'))}</h4>${linesSkeletonHtml(2)}</section>`;
 const items=d.items||[];const m=matchView.match;
 const posOf=name=>{const i=items.findIndex(x=>mdNormName(x.team)===mdNormName(name));return i<0?null:i+1;};
 const hp=posOf(m.home),ap=posOf(m.away);
 if(!items.length||(hp===null&&ap===null))return `<section><h4>${esc(t('mdTable'))}</h4><div class="empty-state"><p>${esc(t('mdTableEmpty'))}</p></div></section>`;
 const summary=[hp?esc(t('mdPosOf').replace('{team}',teamName(m.home)).replace('{pos}','#'+hp)):'',ap?esc(t('mdPosOf').replace('{team}',teamName(m.away)).replace('{pos}','#'+ap)):''].filter(Boolean).join(' · ');
 const rows=items.map((x,i)=>{const mine=mdNormName(x.team)===mdNormName(m.home)||mdNormName(x.team)===mdNormName(m.away);return `<tr${mine?' class="is-team"':''}><td>${i+1}</td><td>${esc(teamName(x.team))}</td><td>${esc(x.played)}</td><td>${esc(x.won??'–')}</td><td>${esc(x.drawn??'–')}</td><td>${esc(x.lost??'–')}</td><td>${esc(x.gd)}</td><td><b>${esc(x.points)}</b></td></tr>`;}).join('');
 return `<section><h4>${esc(t('mdTable'))}${d.league_filter?' — '+esc(d.league_filter):''}</h4>${summary?`<p>${summary}</p>`:''}${freshnessHtml(d)}<div class="table-scroll"><table><thead><tr><th>#</th><th>${esc(t('mdClub'))}</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GD</th><th>Pts</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}
function mdNewsHtml(){
 if(matchView.newsErr)return errorStateHtml('','matchNews');
 const d=matchView.news;
 if(!d)return `<section><h4>${esc(t('news'))}</h4>${linesSkeletonHtml(2)}</section>`;
 if(!d.length)return `<section><h4>${esc(t('news'))}</h4><div class="empty-state"><p>${esc(t('mdNewsEmpty'))}</p></div><small>${esc(t('mdNewsNote'))}</small></section>`;
 return `<section><h4>${esc(t('news'))}</h4><div class="news-list">${d.map(a=>`<article class="news-card"><div class="news-body"><small><span class="live">${esc(a.label||'تقرير كووورة برو')}</span> · ${esc(leagueName({league:a.league}))}${a.published?' · '+esc(new Date(a.published).toLocaleString(mdLocale(),{dateStyle:'medium',timeStyle:'short'})):''}</small><h3><a href="${esc(a.link)}">${esc(a.headline)}</a></h3><p>${esc(a.description||'')}</p></div></article>`).join('')}</div><small>${esc(t('mdNewsNote'))}</small></section>`;
}
function mdPanelHtml(){
 switch(matchView.tab){
  case 'events':return mdEventsHtml();
  case 'lineups':return mdLineupsHtml();
  case 'stats':return mdStatsHtml();
  case 'h2h':return mdH2hHtml();
  case 'table':return mdTableHtml();
  case 'ratings':return mdRatingsHtml();
  case 'news':return mdNewsHtml();
  default:return mdOverviewHtml();
 }
}
function renderMatchDetail(){
 const box=document.querySelector('#match-detail');if(!box||!matchView.match)return;
 box.innerHTML=mdHeaderHtml()+mdTabsHtml()+`<div class="md-panel">${mdPanelHtml()}</div>`;
 if(matchView.tab==='table'&&!matchView.standings&&!matchView.standingsErr)loadMatchStandings();
 if(matchView.tab==='news'&&!matchView.news&&!matchView.newsErr)loadMatchNews();
}
async function loadMatchStandings(){
 const m=matchView.match;if(!m)return;const id=matchView.id;
 try{const r=await fetch('/api/stats/standings?league='+encodeURIComponent(m.espn_slug||m.league||''));const d=await r.json();if(!r.ok)throw Error(d.error||'Standings unavailable');if(matchView.id!==id)return;matchView.standings=d;}
 catch(e){if(matchView.id!==id)return;matchView.standingsErr=true;}
 if(matchView.tab==='table')renderMatchDetail();
}
async function loadMatchNews(){
 const id=matchView.id;
 try{const r=await fetch('/api/news?limit=50');const d=await r.json();if(!r.ok)throw Error(d.error||'News unavailable');if(matchView.id!==id)return;matchView.news=(d.items||[]).filter(a=>a&&a.kind==='report'&&String(a.match_id)===String(id));}
 catch(e){if(matchView.id!==id)return;matchView.newsErr=true;}
 if(matchView.tab==='news')renderMatchDetail();
}
retryActions.matchTable=()=>{matchView.standingsErr=false;matchView.standings=null;renderMatchDetail();};
retryActions.matchNews=()=>{matchView.newsErr=false;matchView.news=null;renderMatchDetail();};
async function openMatch(id){
 const box=document.querySelector('#match-detail');if(!box)return;
 matchView.id=String(id);matchView.tab='overview';matchView.standings=null;matchView.standingsErr=false;matchView.news=null;matchView.newsErr=false;
 try{
  const [matchResponse,h2hResponse,centerResponse]=await Promise.all([fetch('/api/matches/'+encodeURIComponent(id)),fetch('/api/matches/'+encodeURIComponent(id)+'/h2h'),fetch('/api/matches/'+encodeURIComponent(id)+'/center')]);
  const [matchData,h2h,center]=await Promise.all([matchResponse.json(),h2hResponse.json(),centerResponse.json()]);
  if(!matchResponse.ok||!h2hResponse.ok||!centerResponse.ok)throw Error(matchData.error||h2h.error||center.error||'Match centre unavailable');
  if(matchView.id!==String(id))return;
  matchView.match=matchData.item;matchView.h2h=h2h;matchView.center=center;
  renderMatchDetail();
  loadMatchAnalytics(id);
 }catch(error){if(matchView.id===String(id))box.innerHTML=errorStateHtml(error.message,'match');}
}
const matchDetailEl=document.querySelector('#match-detail');
if(matchDetailEl){
 matchDetailEl.addEventListener('click',event=>{
  const tab=event.target.closest('[data-mdtab]');
  if(tab){if(matchView.tab!==tab.dataset.mdtab){matchView.tab=tab.dataset.mdtab;renderMatchDetail();}return;}
  const chat=event.target.closest('[data-mdchat]');
  if(chat){
   const input=document.querySelector('#community-chat-match');if(input)input.value=chat.dataset.mdchat;
   document.querySelector('#community')?.scrollIntoView({behavior:'smooth'});
   if(typeof communityStartChat==='function')communityStartChat(chat.dataset.mdchat);
  }
 });
}
window.KoooraMatch={open:openMatch,refresh:()=>{if(matchView.match)renderMatchDetail();}};
