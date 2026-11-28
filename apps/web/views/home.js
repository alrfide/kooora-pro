/* KOOORA PRO — Stage 3 home view. Lazily loaded by renderHome() in app.js
   (never part of the initial payload; see packages/config/performance-budget.json).
   Composes the landing page from the same real data as the rest of the app:
   the matches feed (feedData), /api/news, /api/stats/standings|top-scorers|
   top-assists, /api/hub/transfers and /api/community/posts. Nothing is
   invented: sections without data render an honest empty state. There is
   no view-count analytics, so there is no "most watched" section — the
   community block ranks posts by their real likes and comments instead. */
Object.assign(dict.en,{homeYourTeams:'Your teams',homeToday:"Today's matches",homeLiveEmpty:'No live matches right now.',homeNoToday:'No matches are scheduled for today.',homeAllMatches:'All matches',homeViewAll:'View all',homeFeatured:'Featured',homeUpcoming:'Big matches coming up',homeUpcomingEmpty:'No upcoming fixtures are stored yet.',homeAssists:'Top assists',homeStoredBasis:'Based on stored records only',homeNoStandings:'No final match results stored.',homeNoScorers:'No recorded goals available.',homeNoAssists:'No recorded assists available.',colClub:'Club',homeFullStats:'Full tables & stats',homeTransfers:'Latest transfers',homeTransfersEmpty:'No transfer records yet. This section only shows editorially reviewed transfer records — nothing is invented.',homeTransfersNote:'Reviewed transfer records only; fees are shown only when recorded.',transferType_permanent:'Permanent',transferType_loan:'Loan',transferType_free:'Free transfer',transferType_unknown:'Undisclosed',homeBuzz:'Most discussed in the community',homeBuzzEyebrow:'COMMUNITY PULSE',homeBuzzNote:'Ranked by real likes and comments on community posts.',homeBuzzEmpty:'No community activity yet — be the first to post.',homeLikes:'likes',homeComments:'comments',proofLive:'live now',proofToday:'matches today',proofLeagues:'competitions',proofStories:'news stories'});
Object.assign(dict.ar,{homeYourTeams:'فرقك',homeToday:'مباريات اليوم',homeLiveEmpty:'لا توجد مباريات مباشرة الآن.',homeNoToday:'لا توجد مباريات مجدولة اليوم.',homeAllMatches:'كل المباريات',homeViewAll:'عرض الكل',homeFeatured:'مميز',homeUpcoming:'أهم المباريات القادمة',homeUpcomingEmpty:'لا توجد مباريات قادمة مخزنة بعد.',homeAssists:'أفضل صانعي الأهداف',homeStoredBasis:'بناءً على السجلات المخزنة فقط',homeNoStandings:'لا توجد نتائج نهائية مخزنة.',homeNoScorers:'لا توجد أهداف مسجلة متاحة.',homeNoAssists:'لا توجد تمريرات حاسمة مسجلة متاحة.',colClub:'النادي',homeFullStats:'الجداول والإحصائيات كاملة',homeTransfers:'أحدث الانتقالات',homeTransfersEmpty:'لا توجد سجلات انتقالات بعد. يعرض هذا القسم فقط سجلات الانتقالات المراجعة تحريرياً — لا شيء مخترع.',homeTransfersNote:'سجلات انتقالات مراجعة فقط؛ تُعرض الرسوم فقط عند تسجيلها.',transferType_permanent:'انتقال دائم',transferType_loan:'إعارة',transferType_free:'انتقال حر',transferType_unknown:'غير معلن',homeBuzz:'الأكثر نقاشاً في المجتمع',homeBuzzEyebrow:'نبض المجتمع',homeBuzzNote:'مرتبة حسب الإعجابات والتعليقات الحقيقية على منشورات المجتمع.',homeBuzzEmpty:'لا نشاط في المجتمع بعد — كن أول من ينشر.',homeLikes:'إعجاب',homeComments:'تعليق',proofLive:'مباشرة الآن',proofToday:'مباراة اليوم',proofLeagues:'بطولة',proofStories:'خبراً رياضياً'});
const homeData={news:null,standings:null,scorers:null,assists:null,transfers:null,buzz:null,personal:null,errors:{}};
let homePersonalFor=null,homePersonalBusy=false;
function homePersonalHtml(){
 if(typeof fanToken==='undefined'||!fanToken)return '';
 if(homePersonalFor!==fanToken){loadHomePersonal();return '';}
 const d=homeData.personal;
 if(!d||!d.personalized||!(d.items||[]).length)return '';
 return `<div class="home-block">${homeHead('YOUR FOOTBALL',t('homeYourTeams'),'#fan',t('homeViewAll'))}<div class="fan-list">${d.items.slice(0,4).map(m=>`<article class="fan-item"><strong>${esc(teamName(m.home))} vs ${esc(teamName(m.away))}</strong><span>${esc(leagueName(m))}</span><small>${esc(m.kickoff||'')} · ${esc(label(m.status))}</small></article>`).join('')}</div></div>`;
}
async function loadHomePersonal(){
 if(homePersonalBusy||typeof fanFetch==='undefined')return;homePersonalBusy=true;
 const token=fanToken;
 try{const r=await fanFetch('/api/personalized/home');const d=await r.json();homeData.personal=r.ok?d:{items:[]};}
 catch(e){homeData.personal={items:[]};}
 homePersonalFor=token;homePersonalBusy=false;
 if(homeMounted)homeRenderAll();
}
let homeMounted=false;
function homeLocale(){return currentLang==='ar'?'ar':(document.documentElement.lang||'en');}
function homeHead(eyebrow,title,linkHref,linkText){
 return `<div class="section-head"><div><div class="eyebrow">${esc(eyebrow)}</div><h2>${esc(title)}</h2></div>${linkHref?`<a class="btn btn-ghost" href="${linkHref}">${esc(linkText)}</a>`:''}</div>`;
}
function homeLiveHtml(){
 if(!feedData)return `<div class="home-block">${linesSkeletonHtml(1)}</div>`;
 const live=(feedData.items||[]).filter(isLiveMatch);
 if(!live.length)return `<div class="home-block"><div class="empty-state"><h3>${esc(t('liveNow'))}</h3><p>${esc(t('homeLiveEmpty'))}</p></div></div>`;
 return `<div class="home-block">${liveStripHtml(live,homeLocale())}</div>`;
}
function homeTodayHtml(){
 const head=homeHead(t('matchday'),t('homeToday'),'#matches',t('homeViewAll'));
 if(!feedData)return `<div class="home-block">${head}${feedSkeletonHtml()}</div>`;
 const todays=filterMatches(feedData.items||[],'today',localDayStr(new Date()));
 if(!todays.length)return `<div class="home-block">${head}<div class="empty-state"><h3>${esc(t('homeToday'))}</h3><p>${esc(t('homeNoToday'))}</p><a class="btn home-more" href="#calendar">${esc(t('dockCalendar'))}</a></div></div>`;
 const groups=groupMatches(todays,currentLang).slice(0,3).map(g=>groupHtml(g,homeLocale())).join('');
 return `<div class="home-block">${head}${groups}<a class="btn btn-ghost home-more" href="#matches">${esc(t('homeAllMatches'))}</a></div>`;
}
function homeLeaguesHtml(){
 if(!feedData)return '';
 const groups=groupMatches(feedData.items||[],currentLang);
 if(!groups.length)return '';
 const chips=groups.map(g=>{const m=g.items[0];return `<a class="chip" href="/league/${esc(leagueSlugFor(m.league))}">${esc(leagueName(m))} · ${g.items.length}</a>`;}).join('');
 return `<div class="home-block">${homeHead(t('competitions'),t('leagues'),'#leagues',t('homeViewAll'))}<div class="home-leagues">${chips}</div></div>`;
}
function homeNewsCard(a,featured){
 const cls='news-card'+(featured?' news-card--featured':'');
 const tag=featured?`<span class="home-featured-tag">${esc(t('homeFeatured'))}</span> · `:'';
 const when=a.published?' · '+esc(new Date(a.published).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):'';
 if(a.kind==='report')return `<article class="${cls}"><div class="news-body"><small>${tag}<span class="live">${esc(a.label||'تقرير كووورة برو')}</span> · ${esc(leagueName({league:a.league}))}${when}</small><h3><a href="${esc(a.link)}">${esc(a.headline)}</a></h3><p>${esc(a.description||'')}</p></div></article>`;
 return `<article class="${cls}">${a.image?`<img class="news-img" src="${esc(a.image)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:''}<div class="news-body"><small>${tag}${esc(leagueName({league:a.league}))}${when}</small><h3>${a.link?`<a href="${esc(a.link)}" target="_blank" rel="noopener">${esc(a.headline)}</a>`:esc(a.headline)}</h3><p>${esc(a.description||'')}</p></div></article>`;
}
function homeNewsHtml(){
 let inner='';
 const data=homeData.news||lastNewsData;
 if(homeData.errors.news)inner=errorStateHtml(t('newsUnavailable'),'homeNews');
 else if(!data)inner='<div class="skeleton-groups" aria-hidden="true">'+('<article class="news-card"><div class="news-body"><div class="skel-line w40"></div><div class="skel-line w80"></div><div class="skel-line w60"></div></div></article>').repeat(3)+'</div>';
 else{
  const items=(data.items||[]).slice(0,5);
  inner=items.length?`<div class="news-list">${homeNewsCard(items[0],true)}${items.slice(1).map(a=>homeNewsCard(a,false)).join('')}</div>`:`<div class="empty-state"><p>${esc(data.note||t('newsUnavailable'))}</p></div>`;
 }
 return `<div class="home-block">${homeHead('NEWSROOM',t('news'),'#news',t('homeViewAll'))}${inner}</div>`;
}
function homeUpcomingHtml(){
 if(!feedData)return '';
 const head=homeHead(t('tabUpcoming'),t('homeUpcoming'),'#matches',t('homeViewAll'));
 const items=(feedData.items||[]).filter(m=>!isLiveMatch(m)&&!isFinishedMatch(m));
 if(!items.length)return `<div class="home-block">${head}<div class="empty-state"><p>${esc(t('homeUpcomingEmpty'))}</p></div></div>`;
 const prio=currentLang==='ar'?LEAGUE_PRIORITY_AR:LEAGUE_PRIORITY_DEFAULT;
 const rank=m=>{const i=prio.indexOf(leagueKeyOf(m));return i<0?prio.length:i;};
 let picked=items.filter(m=>rank(m)<8).sort((a,b)=>String(a.kickoff||'').localeCompare(String(b.kickoff||''))).slice(0,4);
 if(picked.length<2)picked=items.slice().sort((a,b)=>(rank(a)-rank(b))||String(a.kickoff||'').localeCompare(String(b.kickoff||''))).slice(0,4);
 const groups=groupMatches(picked,currentLang).map(g=>groupHtml(g,homeLocale())).join('');
 return `<div class="home-block">${head}${groups}</div>`;
}
function homeStandingsHtml(){
 let inner='';
 const d=homeData.standings;
 if(homeData.errors.stats)inner=errorStateHtml('','homeStats');
 else if(!d)inner=linesSkeletonHtml(2);
 else if(!(d.items||[]).length)inner=`<p>${esc(t('homeNoStandings'))}</p>`;
 else inner=`<small>${esc(t('homeStoredBasis'))}</small>${freshnessHtml(d)}<div class="table-scroll"><table><thead><tr><th>#</th><th>${esc(t('colClub'))}</th><th>P</th><th>GD</th><th>Pts</th></tr></thead><tbody>${d.items.slice(0,6).map((x,i)=>`<tr><td>${i+1}</td><td>${esc(teamName(x.team))}</td><td>${esc(x.played)}</td><td>${esc(x.gd)}</td><td><b>${esc(x.points)}</b></td></tr>`).join('')}</tbody></table></div>`;
 const league=d&&d.league_filter?leagueName({league:d.league_filter}):'';
 return `<article class="stats-panel"><h3>${esc(t('standingsTitle'))}${league?' — '+esc(league):''}</h3>${inner}<a class="btn btn-ghost home-more" href="#directory">${esc(t('homeFullStats'))}</a></article>`;
}
function homePlayerRow(x,countKey){
 return `<div class="scorer-row"><span><button type="button" class="player-link" data-player-link data-player="${esc(x.player)}" data-team="${esc(x.team||'')}">${esc(x.player)}</button> <small>${esc(teamName(x.team||''))}</small></span><b>${esc(x[countKey])}</b></div>`;
}
function homeScorersHtml(){
 let inner='';
 const d=homeData.scorers;
 if(homeData.errors.stats)inner=errorStateHtml('','homeStats');
 else if(!d)inner=linesSkeletonHtml(2);
 else if(!(d.items||[]).length)inner=`<p>${esc(t('homeNoScorers'))}</p>`;
 else inner=d.items.slice(0,5).map(x=>homePlayerRow(x,'goals')).join('')+freshnessHtml(d);
 return `<article class="stats-panel"><h3>${esc(t('scorersTitle'))}</h3>${inner}<a class="btn btn-ghost home-more" href="#directory">${esc(t('homeFullStats'))}</a></article>`;
}
function homeAssistsHtml(){
 let inner='';
 const d=homeData.assists;
 if(homeData.errors.stats)inner=errorStateHtml('','homeStats');
 else if(!d)inner=linesSkeletonHtml(2);
 else if(!(d.items||[]).length)inner=`<p>${esc(t('homeNoAssists'))}</p>`;
 else inner=d.items.slice(0,5).map(x=>homePlayerRow(x,'assists')).join('')+freshnessHtml(d);
 return `<article class="stats-panel"><h3>${esc(t('homeAssists'))}</h3>${inner}<a class="btn btn-ghost home-more" href="#directory">${esc(t('homeFullStats'))}</a></article>`;
}
function homeTransfersHtml(){
 let inner='';
 const d=homeData.transfers;
 if(homeData.errors.transfers)inner=errorStateHtml('','homeTransfers');
 else if(!d)inner=linesSkeletonHtml(2);
 else if(!(d.items||[]).length)inner=`<div class="empty-state"><h3>${esc(t('homeTransfers'))}</h3><p>${esc(t('homeTransfersEmpty'))}</p></div>`;
 else inner=(d.items||[]).slice(0,6).map(x=>`<div class="scorer-row"><span><b>${esc(x.player_name||'')}</b><small>${esc(teamName(x.from_team||''))||'—'} <span class="transfer-arrow">→</span> ${esc(teamName(x.to_team||''))||'—'}</small><small>${esc(x.effective_date||'')} · ${esc(x.source||'')}</small></span><span class="chip">${esc(t('transferType_'+(x.transfer_type||'unknown')))}</span></div>`).join('')+`<small>${esc(t('homeTransfersNote'))}</small>`;
 return `<div class="home-block">${homeHead('TRANSFERS',t('homeTransfers'),'#transfers',t('homeViewAll'))}${inner}</div>`;
}
function homeBuzzHtml(){
 let inner='';
 const d=homeData.buzz;
 if(homeData.errors.buzz)inner=errorStateHtml('','homeBuzz');
 else if(!d)inner=linesSkeletonHtml(2);
 else{
  const posts=(d.items||[]).map(p=>({...p,buzzScore:(p.likes||0)+(p.comments||0)})).filter(p=>p.buzzScore>0).sort((a,b)=>b.buzzScore-a.buzzScore).slice(0,3);
  inner=posts.length?posts.map(p=>`<div class="scorer-row"><span><b>${esc(p.username||'')}</b><small>${esc(String(p.content||'').slice(0,120))}</small></span><span class="buzz-counts"><span title="${esc(t('homeLikes'))}">♥</span> <b>${esc(p.likes||0)}</b> · <span title="${esc(t('homeComments'))}">💬</span> <b>${esc(p.comments||0)}</b></span></div>`).join('')+`<small>${esc(t('homeBuzzNote'))}</small>`:`<div class="empty-state"><p>${esc(t('homeBuzzEmpty'))}</p></div>`;
 }
 return `<div class="home-block">${homeHead(t('homeBuzzEyebrow'),t('homeBuzz'),'#community',t('homeViewAll'))}${inner}</div>`;
}
function heroProofHtml(){
 if(!feedData)return '';
 const items=feedData.items||[];const chips=[];
 const live=items.filter(isLiveMatch).length;
 if(live)chips.push([live,'proofLive']);
 const today=filterMatches(items,'today',localDayStr(new Date())).length;
 if(today)chips.push([today,'proofToday']);
 const leagues=groupMatches(items,currentLang).length;
 if(leagues)chips.push([leagues,'proofLeagues']);
 const total=(homeData.news&&homeData.news.total)||(lastNewsData&&lastNewsData.total);
 if(total)chips.push([total,'proofStories']);
 return chips.map(([n,k])=>`<span class="chip proof-chip"><b>${esc(Number(n).toLocaleString(homeLocale()))}</b> ${esc(t(k))}</span>`).join('');
}
function homeRenderAll(){
 const proof=document.querySelector('#hero-proof');if(proof)proof.innerHTML=heroProofHtml();
 const root=document.querySelector('#home-root');if(!root)return;
 root.innerHTML=homeLiveHtml()+homeTodayHtml()+homePersonalHtml()+homeLeaguesHtml()+homeNewsHtml()+homeUpcomingHtml()
  +`<div class="home-block"><div class="home-grid">${homeStandingsHtml()}${homeScorersHtml()}${homeAssistsHtml()}</div></div>`
  +homeTransfersHtml()+homeBuzzHtml();
}
async function loadHomeNews(){
 if(homeData.news){homeRenderAll();return;}
 try{const d=await fetchShared('news','/api/news?limit=12');homeData.news=d;homeData.errors.news=false;}
 catch(e){homeData.errors.news=true;}
 homeRenderAll();
}
async function loadHomeStats(){
 try{
  const [td,sd,ad]=await Promise.all([fetchShared('standings','/api/stats/standings'),fetchShared('scorers','/api/stats/top-scorers'),fetchShared('assists','/api/stats/top-assists')]);
  homeData.standings=td;homeData.scorers=sd;homeData.assists=ad;homeData.errors.stats=false;
 }catch(e){homeData.errors.stats=true;}
 homeRenderAll();
}
async function loadHomeTransfers(){
 try{const d=await fetchShared('transfers','/api/hub/transfers?limit=100');homeData.transfers=d;homeData.errors.transfers=false;}
 catch(e){homeData.errors.transfers=true;}
 homeRenderAll();
}
async function loadHomeBuzz(){
 try{const d=await fetchShared('posts','/api/community/posts?limit=40');homeData.buzz=d;homeData.errors.buzz=false;}
 catch(e){homeData.errors.buzz=true;}
 homeRenderAll();
}
retryActions.homeNews=()=>{homeData.errors.news=false;homeRenderAll();loadHomeNews();};
retryActions.homeStats=()=>{homeData.errors.stats=false;homeRenderAll();loadHomeStats();};
retryActions.homeTransfers=()=>{homeData.errors.transfers=false;homeRenderAll();loadHomeTransfers();};
retryActions.homeBuzz=()=>{homeData.errors.buzz=false;homeRenderAll();loadHomeBuzz();};
retryActions.homeFeed=()=>load({force:true});
function openHomeMatch(id){
 const cards=document.querySelector('#cards');if(!cards||!id)return;
 let btn=cards.querySelector(`[data-match-id="${CSS.escape(id)}"]`);
 if(!btn){btn=document.createElement('button');btn.type='button';btn.dataset.matchId=id;btn.hidden=true;cards.appendChild(btn);btn.click();btn.remove();}
 else btn.click();
 const detail=document.querySelector('#match-detail');
 if(detail)setTimeout(()=>detail.scrollIntoView({behavior:'smooth',block:'nearest'}),60);
}
const homeRootEl=document.querySelector('#home-root');
if(homeRootEl){
 homeRootEl.addEventListener('click',event=>{
  const toggle=event.target.closest('[data-collapse]');
  if(toggle){
   const key=toggle.dataset.collapse;
   if(collapsedLeagues.has(key))collapsedLeagues.delete(key);else collapsedLeagues.add(key);
   const group=toggle.closest('.league-group');
   if(group){const collapsed=collapsedLeagues.has(key);group.classList.toggle('is-collapsed',collapsed);toggle.setAttribute('aria-expanded',collapsed?'false':'true');toggle.setAttribute('aria-label',collapsed?t('expandWord'):t('collapseWord'));const chev=toggle.querySelector('.league-chev');if(chev)chev.textContent=collapsed?'▸':'▾';}
   return;
  }
  const opener=event.target.closest('[data-match-id]');
  if(opener)openHomeMatch(opener.dataset.matchId);
 });
}
function homeMount(){
 if(homeMounted)return;homeMounted=true;
 homeRenderAll();
 loadHomeNews();loadHomeStats();loadHomeTransfers();loadHomeBuzz();
}
function homeRefresh(){if(!homeMounted){homeMount();return;}homeRenderAll();}
window.KoooraHome={mount:homeMount,refresh:homeRefresh};
