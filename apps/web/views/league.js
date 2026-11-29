/* KOOORA PRO — Stage 5 league view. Lazily loaded by openLeagueView()
   in app.js the first time a competition is opened from the leagues
   list (never part of the initial payload; see
   packages/config/performance-budget.json). Tabs are fed only by real
   endpoints: matches by /api/matches?league=, the table by
   /api/stats/standings?league= and scorers by /api/stats/top-scorers
   filtered to the clubs in that table (the leaderboards endpoint has
   no league dimension, so the table's club set is the honest filter).
   The standings payload carries no form column and no zone metadata,
   so the table renders plain — no invented form, no guessed
   qualification/relegation cutoffs. */
Object.assign(dict.en,{lgNoMatches:'No stored matches for this competition yet.',lgNoTable:'No standings table is available for this competition yet.',lgNoScorers:'No recorded goals for clubs in this table yet.',lgScorersNote:'From stored goal events only, filtered to the clubs in this league table.',lgClub:'Club',lgStoredBasis:'Based on stored final results only'});
Object.assign(dict.ar,{lgNoMatches:'لا توجد مباريات محفوظة لهذه البطولة بعد.',lgNoTable:'لا يوجد جدول ترتيب متاح لهذه البطولة بعد.',lgNoScorers:'لا توجد أهداف مسجلة لأندية هذا الجدول بعد.',lgScorersNote:'من أحداث الأهداف المحفوظة فقط، مصفاة على أندية جدول هذه البطولة.',lgClub:'النادي',lgStoredBasis:'بناءً على النتائج النهائية المحفوظة فقط'});
const leagueViewData={key:'',name:'',rawName:'',country:'',tab:'matches',matches:null,table:null,scorers:null,scorersErr:false,err:''};
const LG_TABS=[['matches','matches'],['table','standingsTitle'],['scorers','scorersTitle']];
function lgLocale(){return currentLang==='ar'?'ar':(document.documentElement.lang||'en');}
function lgStandingsTable(rows){
 return `<div class="table-scroll"><table class="standings-table"><thead><tr><th>#</th><th>${esc(t('lgClub'))}</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GF</th><th>GA</th><th>GD</th><th>Pts</th></tr></thead><tbody>${rows.map((x,i)=>`<tr><td>${i+1}</td><td><span class="team-link" data-team-hub="${esc('team:'+String(x.team||'').toLowerCase().replaceAll(' ','-'))}" title="صفحة النادي">${esc(teamName(x.team))}</span></td><td>${esc(x.played)}</td><td>${esc(x.won)}</td><td>${esc(x.drawn)}</td><td>${esc(x.lost)}</td><td>${esc(x.gf)}</td><td>${esc(x.ga)}</td><td>${esc(x.gd)}</td><td><b>${esc(x.points)}</b></td></tr>`).join('')}</tbody></table></div>`;
}
function lgMatchesHtml(){
 const items=leagueViewData.matches||[];
 if(!items.length)return `<div class="empty-state"><p>${esc(t('lgNoMatches'))}</p></div>`;
 const live=items.filter(isLiveMatch);
 const upcoming=items.filter(m=>!isLiveMatch(m)&&!isFinishedMatch(m)).sort((a,b)=>String(a.kickoff||'').localeCompare(String(b.kickoff||'')));
 const results=items.filter(isFinishedMatch).sort((a,b)=>String(b.kickoff||'').localeCompare(String(a.kickoff||'')));
 const block=(list,head)=>list.length?`<h3 class="lg-subhead">${esc(head)}</h3>${list.map(m=>rowHtml(m,lgLocale())).join('')}`:'';
 return block(live,t('tabLive'))+block(upcoming,t('tabUpcoming'))+block(results,t('tabResults'));
}
function lgTableHtml(){
 const env=leagueViewData.table;
 if(!env)return linesSkeletonHtml(2);
 const rows=env.items||[];
 if(!rows.length)return `<div class="empty-state"><p>${esc(t('lgNoTable'))}</p></div>`;
 return `<small>${esc(t('lgStoredBasis'))} · ${esc(t('sourceWord'))}: ${esc(env.source||'')}</small>${freshnessHtml(env)}${lgStandingsTable(rows)}`;
}
function lgScorersHtml(){
 if(leagueViewData.scorersErr)return errorStateHtml('','leagueScorers');
 const items=leagueViewData.scorers;
 if(!items)return linesSkeletonHtml(2);
 if(!items.length)return `<div class="empty-state"><p>${esc(t('lgNoScorers'))}</p></div>`;
 return `<small>${esc(t('lgScorersNote'))}</small>${items.map(x=>`<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(teamName(x.team||''))}</small></span><b>${esc(x.goals)}</b></div>`).join('')}`;
}
function renderLeagueView(){
 const root=document.querySelector('#league-root');if(!root)return;
 const v=leagueViewData;
 const country=v.country?(currentLang==='ar'?(COUNTRY_AR[v.country]||v.country):v.country):'';
 let body='';
 if(v.err)body=errorStateHtml(v.err,'league');
 else if(v.tab==='matches')body=v.matches?lgMatchesHtml():linesSkeletonHtml(3);
 else if(v.tab==='table')body=lgTableHtml();
 else body=lgScorersHtml();
 root.innerHTML=`<div class="profile-head"><div><div class="eyebrow">${esc(t('competitions'))}</div><h3>${esc(v.name)}</h3><small>${esc(country)}</small></div><button type="button" class="btn btn-ghost" data-lg-close>${esc(t('close'))}</button></div><div class="hub-tabs" role="tablist">${LG_TABS.map(([id,key])=>`<button type="button" class="hub-tab${v.tab===id?' is-active':''}" data-lgtab="${id}" role="tab" aria-selected="${v.tab===id?'true':'false'}">${esc(t(key))}</button>`).join('')}</div><div class="hub-panel">${body}</div>`;
}
async function lgLoadScorers(){
 if(leagueViewData.scorers||leagueViewData.scorersErr)return;
 try{
  const r=await fetch('/api/stats/top-scorers?limit=100');const d=await r.json();
  if(!r.ok)throw Error(d.error||'Scorers unavailable');
  const clubs=new Set(((leagueViewData.table&&leagueViewData.table.items)||[]).map(x=>String(x.team||'').toLowerCase()));
  leagueViewData.scorers=(d.items||[]).filter(x=>clubs.has(String(x.team||'').toLowerCase())||(x.teams||[]).some(tm=>clubs.has(String(tm).toLowerCase()))).slice(0,20);
 }catch(_){leagueViewData.scorersErr=true;}
 if(leagueViewData.tab==='scorers')renderLeagueView();
}
async function openLeague(key){
 const v=leagueViewData;
 v.key=String(key);v.tab='matches';v.matches=null;v.table=null;v.scorers=null;v.scorersErr=false;v.err='';
 const sample=((feedData&&feedData.items)||[]).find(m=>leagueKeyOf(m)===v.key);
 v.rawName=(sample&&sample.league)||(LEAGUE_NAMES[v.key]&&LEAGUE_NAMES[v.key].en)||v.key;
 v.name=leagueName(sample||{espn_slug:v.key,league:v.rawName});
 v.country=(sample&&sample.country)||'';
 renderLeagueView();
 try{
  const standingsParam=LEAGUE_NAMES[v.key]?v.key:v.rawName;
  const [mRes,tRes]=await Promise.all([fetch(`/api/matches?league=${encodeURIComponent(v.rawName)}&limit=250`),fetch(`/api/stats/standings?league=${encodeURIComponent(standingsParam)}`)]);
  const [mData,tData]=await Promise.all([mRes.json(),tRes.json()]);
  if(!mRes.ok)throw Error(mData.error||'League matches unavailable');
  if(leagueViewData.key!==String(key))return;
  v.matches=Array.isArray(mData.items)?mData.items:[];
  v.table=tRes.ok?tData:{items:[]};
 }catch(error){if(leagueViewData.key===String(key)){v.err=error.message;}}
 renderLeagueView();
}
const leagueRootEl=document.querySelector('#league-root');
if(leagueRootEl){
 leagueRootEl.addEventListener('click',event=>{
  const close=event.target.closest('[data-lg-close]');
  if(close){const section=document.querySelector('#league');if(section)section.hidden=true;return;}
  const tab=event.target.closest('[data-lgtab]');
  if(tab){leagueViewData.tab=tab.dataset.lgtab;if(leagueViewData.tab==='scorers')lgLoadScorers();renderLeagueView();return;}
  const matchBtn=event.target.closest('[data-match-id]');
  if(matchBtn)openMatchDetail(matchBtn.dataset.matchId);
 });
}
retryActions.leagueScorers=()=>{leagueViewData.scorersErr=false;leagueViewData.scorers=null;lgLoadScorers();renderLeagueView();};
window.KoooraLeague={open:openLeague,refresh:()=>{if(leagueViewData.key)renderLeagueView();}};
