/* KOOORA PRO — home view (slimmed by the owner's decision, 2026-11-28).
   Lazily loaded by renderHome() in app.js (never part of the initial
   payload; see packages/config/performance-budget.json). Home is a
   gateway, not a digest: the hero (static HTML in index.html, plus the
   proof chips below) + the live-now strip + competitions + news teasers
   — and nothing else. Everything renders from the two boot payloads:
   the matches feed (feedData) and the shared /api/news fetch, so home
   adds no boot request of its own beyond /api/news (deduped with the
   news section via fetchShared). Today's matches, big fixtures, tables,
   scorers, assists, transfers and community live on their own pages
   (matches, directory, transfers, community) and are fetched when those
   pages are first opened — never at boot. Nothing is invented: a block
   without data renders an honest empty state. */
Object.assign(dict.en,{homeLiveEmpty:'No live matches right now.',homeViewAll:'View all',homeFeatured:'Featured',proofLive:'live now',proofToday:'matches today',proofLeagues:'competitions',proofStories:'news stories'});
Object.assign(dict.ar,{homeLiveEmpty:'لا توجد مباريات مباشرة الآن.',homeViewAll:'عرض الكل',homeFeatured:'مميز',proofLive:'مباشرة الآن',proofToday:'مباراة اليوم',proofLeagues:'بطولة',proofStories:'خبراً رياضياً'});
const homeData={news:null,errors:{}};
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
 root.innerHTML=homeLiveHtml()+homeLeaguesHtml()+homeNewsHtml();
}
async function loadHomeNews(){
 if(homeData.news){homeRenderAll();return;}
 try{const d=await fetchShared('news','/api/news?limit=12');homeData.news=d;homeData.errors.news=false;}
 catch(e){homeData.errors.news=true;}
 homeRenderAll();
}
retryActions.homeNews=()=>{homeData.errors.news=false;homeRenderAll();loadHomeNews();};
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
 loadHomeNews();
}
function homeRefresh(){if(!homeMounted){homeMount();return;}homeRenderAll();}
window.KoooraHome={mount:homeMount,refresh:homeRefresh};
