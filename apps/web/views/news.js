/* KOOORA PRO — Stage 6 news view. Lazily loaded by renderNews()
   in app.js (never part of the initial payload; see
   packages/config/performance-budget.json). Adds what the plain
   list never had: filter chips derived only from real item fields
   (kind and league), a featured top story, and an in-app article
   view for KOOORA PRO reports. The list payloads (/api/news,
   /api/reports) carry only a report's first paragraph as its
   description, so the article view first paints that lead, then
   swaps in the full body from the report-detail endpoint
   (/api/reports/<id>, paragraphs) when it arrives, keeping the
   match link, related reports and the canonical /report/<id>
   page link. Provider headlines keep
   linking out to their source — their text is never re-hosted. */
Object.assign(dict.en,{newsAll:'All',newsReports:'Match reports',newsLatest:'Latest',newsFeatured:'Featured',newsBack:'Back to news',newsFullText:'Read the full report',newsRelated:'Related reports',newsOpenMatch:'Open the match centre',newsNoFilter:'No stories match this filter yet.',newsMore:'Show more stories',newsLead:'Lead of the report — the full text lives on the report page.'});
Object.assign(dict.ar,{newsAll:'الكل',newsReports:'تقارير المباريات',newsLatest:'الأحدث',newsFeatured:'مميز',newsBack:'عودة إلى الأخبار',newsFullText:'قراءة التقرير الكامل',newsRelated:'تقارير ذات صلة',newsOpenMatch:'فتح مركز المباراة',newsNoFilter:'لا توجد أخبار مطابقة لهذا المرشح بعد.',newsMore:'عرض المزيد من الأخبار',newsLead:'مقدمة التقرير — النص الكامل في صفحة التقرير.'});
const newsView={filter:'all',articleId:null,shown:10,expanded:false,full:{}};
function newsApplyFilter(items,filter){
 const list=(Array.isArray(items)?items:[]).filter(a=>a&&a.headline);
 if(filter==='reports')return list.filter(a=>a.kind==='report');
 if(filter==='latest')return list.slice().sort((a,b)=>String(b.published||'').localeCompare(String(a.published||'')));
 if(filter.startsWith('league:')){const lg=filter.slice(7);return list.filter(a=>(a.league||'')===lg);}
 return list;
}
function newsLeagues(items){
 const seen=[];
 for(const a of items||[]){const lg=a&&a.league;if(lg&&!seen.includes(lg))seen.push(lg);}
 return seen;
}
function newsWhen(a){return a.published?' · '+esc(new Date(a.published).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):'';}
function newsCard(a,featured){
 const cls='news-card'+(featured?' news-card--featured':'');
 const tag=featured?`<span class="home-featured-tag">${esc(t('newsFeatured'))}</span> · `:'';
 if(a.kind==='report')return `<article class="${cls}"><div class="news-body"><small>${tag}<span class="live">${esc(a.label||'تقرير كووورة برو')}</span> · ${esc(leagueName({league:a.league}))}${newsWhen(a)}</small><h3><a href="${esc(a.link||('/report/'+a.id))}" data-report-open="${esc(a.id)}">${esc(a.headline)}</a></h3><p>${esc(a.description||'')}</p></div></article>`;
 return `<article class="${cls}">${a.image?`<img class="news-img" src="${esc(a.image)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:''}<div class="news-body"><small>${tag}${esc(leagueName({league:a.league}))}${newsWhen(a)}${a.source?' · '+esc(a.source):''}</small><h3>${a.link?`<a href="${esc(a.link)}" target="_blank" rel="noopener">${esc(a.headline)}</a>`:esc(a.headline)}</h3><p>${esc(a.description||'')}</p></div></article>`;
}
function newsChipsHtml(items){
 const chip=(val,label)=>`<button type="button" role="tab" aria-selected="${newsView.filter===val?'true':'false'}" class="feed-tab${newsView.filter===val?' is-active':''}" data-news-filter="${esc(val)}">${esc(label)}</button>`;
 return `<div class="feed-tabs" role="tablist" aria-label="News filters">${chip('all',t('newsAll'))}${chip('reports',t('newsReports'))}${chip('latest',t('newsLatest'))}${newsLeagues(items).map(lg=>chip('league:'+lg,leagueName({league:lg}))).join('')}</div>`;
}
function newsMaybeExpand(count){
 if(newsView.expanded||count<12)return;newsView.expanded=true;
 fetch('/api/news?limit=50').then(r=>r.ok?r.json():null).then(d=>{
  if(d&&Array.isArray(d.items)&&d.items.length>count){lastNewsData=d;renderNewsView(d);}
 }).catch(()=>{});
}
function renderNewsView(data){
 const list=document.querySelector('#news-list');if(!list)return;
 const items=Array.isArray(data&&data.items)?data.items:[];
 if(newsView.articleId){renderNewsArticle(items);return;}
 const filtered=newsApplyFilter(items,newsView.filter);
 let html=newsChipsHtml(items);
 if(!filtered.length)html+=`<div class="empty-state"><p>${esc(t('newsNoFilter'))}</p></div>`;
 else{
  const featured=newsView.filter==='all'||newsView.filter==='latest';
  const page=filtered.slice(0,newsView.shown);
  html+=`<div class="news-list">${page.map((a,i)=>newsCard(a,featured&&i===0)).join('')}</div>`;
  if(filtered.length>page.length)html+=`<button type="button" class="btn btn-ghost" data-news-more>${esc(t('newsMore'))}</button>`;
 }
 list.innerHTML=html;
}
function newsReportTeams(report){
 const m=((feedData&&feedData.items)||[]).find(x=>String(x.id)===String(report.match_id));
 return m?[m.home,m.away]:[];
}
function newsRelated(items,report){
 const teams=newsReportTeams(report);
 return items.filter(a=>a&&a.kind==='report'&&String(a.id)!==String(report.id)&&
  (a.league===report.league||newsReportTeams(a).some(tm=>tm&&teams.includes(tm)))).slice(0,3);
}
function renderNewsArticle(items){
 const list=document.querySelector('#news-list');if(!list)return;
 const report=items.find(a=>a&&a.kind==='report'&&String(a.id)===String(newsView.articleId));
 if(!report){newsView.articleId=null;renderNewsView(lastNewsData);return;}
 const key=String(report.id);
 const full=Array.isArray(newsView.full[key])?newsView.full[key]:null;
 if(!full&&!newsView.full[key]){
  newsView.full[key]='loading';
  fetch('/api/reports/'+encodeURIComponent(key)).then(r=>r.ok?r.json():null).then(d=>{
   const ps=d&&d.item&&Array.isArray(d.item.paragraphs)?d.item.paragraphs.filter(x=>String(x).trim()):null;
   newsView.full[key]=ps&&ps.length?ps:1;
   if(String(newsView.articleId)===key)renderNewsView(lastNewsData);
  }).catch(()=>{newsView.full[key]=1;});
 }
 const paras=(full||String(report.description||'').split('\n\n')).filter(x=>String(x).trim())
  .map(x=>`<p>${String(x).split('\n').map(esc).join('<br>')}</p>`).join('');
 const related=newsRelated(items,report);
 list.innerHTML=`<button type="button" class="btn btn-ghost" data-news-back>← ${esc(t('newsBack'))}</button>`
  +`<article class="news-card news-card--featured"><div class="news-body"><small><span class="live">${esc(report.label||'تقرير كووورة برو')}</span> · ${esc(leagueName({league:report.league}))}${newsWhen(report)} · ${esc(t('sourceWord'))}: ${esc(report.source||'kooora-pro')}</small><h3>${esc(report.headline)}</h3>${paras}${full?'':`<p><small>${esc(t('newsLead'))}</small></p>`}<div class="chip-row">${report.match_id?`<button type="button" class="btn" data-news-match="${esc(report.match_id)}">${esc(t('newsOpenMatch'))}</button>`:''}<a class="btn btn-ghost" href="${esc(report.link||('/report/'+report.id))}">${esc(t('newsFullText'))}</a></div></div></article>`
  +(related.length?`<h3>${esc(t('newsRelated'))}</h3><div class="news-list">${related.map(a=>newsCard(a,false)).join('')}</div>`:'');
}
const newsSectionEl=document.querySelector('#news');
if(newsSectionEl){
 newsSectionEl.addEventListener('click',event=>{
  const open=event.target.closest('[data-report-open]');
  if(open){event.preventDefault();newsView.articleId=open.dataset.reportOpen;newsView.shown=10;renderNewsView(lastNewsData);newsSectionEl.scrollIntoView({behavior:'smooth',block:'start'});return;}
  const chip=event.target.closest('[data-news-filter]');
  if(chip){newsView.filter=chip.dataset.newsFilter;newsView.articleId=null;newsView.shown=10;renderNewsView(lastNewsData);newsMaybeExpand((lastNewsData&&lastNewsData.items||[]).length);return;}
  if(event.target.closest('[data-news-more]')){newsView.shown+=10;newsMaybeExpand((lastNewsData&&lastNewsData.items||[]).length);renderNewsView(lastNewsData);return;}
  if(event.target.closest('[data-news-back]')){newsView.articleId=null;renderNewsView(lastNewsData);return;}
  const matchBtn=event.target.closest('[data-news-match]');
  if(matchBtn)openMatchDetail(matchBtn.dataset.newsMatch);
 });
}
window.KoooraNews={render:renderNewsView,refresh:()=>{if(lastNewsData)renderNewsView(lastNewsData);}};
