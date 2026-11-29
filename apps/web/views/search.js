/* KOOORA PRO — Overhaul Stage 3: global search.
   Lazily loaded by openSearch() in app.js on the first trigger (the hero
   button, Ctrl/Cmd+K or "/"). Queries /api/search — stored matches plus the
   imported canonical club, player and competition directory. The overlay
   stylesheet loads with this module, so the boot payload gains nothing.
   No result is invented: every row comes from the API response. */
Object.assign(dict.en,{searchTitle:'Search KOOORA PRO',searchPlaceholder:'Search matches, clubs, players, competitions…',searchAll:'All',searchMatches:'Matches',searchTeams:'Clubs',searchPlayers:'Players',searchLeagues:'Competitions',searchMin:'Type at least 2 characters.',searchEmpty:'No results for “{q}”. Try another spelling, or search a club, player, competition or fixture.',searchError:'Search is unavailable right now.',searchRetry:'Try again',searchRecent:'Recent searches',searchClearRecent:'Clear',searchHint:'Enter to open · Esc to close',searchNote:'Searches stored matches and the imported club, player and competition directory.',searchSeeAll:'See all {n}',searchResults:'Search results',searchClose:'Close search'});
Object.assign(dict.ar,{searchTitle:'البحث في كووورة برو',searchPlaceholder:'ابحث عن مباراة أو نادٍ أو لاعب أو بطولة…',searchAll:'الكل',searchMatches:'المباريات',searchTeams:'الأندية',searchPlayers:'اللاعبون',searchLeagues:'البطولات',searchMin:'اكتب حرفين على الأقل.',searchEmpty:'لا توجد نتائج لـ «{q}». جرّب كتابة أخرى، أو ابحث عن نادٍ أو لاعب أو بطولة أو مباراة.',searchError:'البحث غير متاح الآن.',searchRetry:'إعادة المحاولة',searchRecent:'عمليات البحث الأخيرة',searchClearRecent:'مسح',searchHint:'Enter للفتح · Esc للإغلاق',searchNote:'يبحث في المباريات المخزنة ودليل الأندية واللاعبين والبطولات المستورد.',searchSeeAll:'عرض الكل ({n})',searchResults:'نتائج البحث',searchClose:'إغلاق البحث'});
const SEARCH_TYPES=['all','match','team','player','league'];
const SEARCH_LABEL={all:'searchAll',match:'searchMatches',team:'searchTeams',player:'searchPlayers',league:'searchLeagues'};
const SEARCH_ICON={match:'⚽',team:'🛡',player:'👤',league:'🏆'};
const SEARCH_GROUP_ORDER=['match','team','player','league'];
const SEARCH_GROUP_CAP=6;
const searchState={el:null,input:null,results:null,type:'all',query:'',items:[],visible:[],active:-1,seq:0,timer:null,controller:null,loading:false,error:'',open:false,returnFocus:null,recent:searchRecent()};
let searchCssReady=null;
function searchRecent(){
 try{const raw=JSON.parse(localStorage.getItem('kooora-recent-searches')||'[]');return Array.isArray(raw)?raw.filter(x=>typeof x==='string').slice(0,6):[];}catch(_){return [];}
}
function searchSaveRecent(){try{localStorage.setItem('kooora-recent-searches',JSON.stringify(searchState.recent));}catch(_){}}
function searchRemember(query){
 const value=String(query||'').trim();if(value.length<2)return;
 const list=searchRecent().filter(item=>item.toLowerCase()!==value.toLowerCase());
 list.unshift(value);searchState.recent=list.slice(0,6);searchSaveRecent();
}
function searchEnsureCss(){
 if(searchCssReady)return searchCssReady;
 searchCssReady=new Promise(resolve=>{
  const link=document.createElement('link');link.rel='stylesheet';link.href='/views/search.css';
  link.onload=resolve;link.onerror=resolve;setTimeout(resolve,1500);
  document.head.appendChild(link);
 });
 return searchCssReady;
}
function searchWhen(value){
 const date=new Date(value);if(isNaN(date))return '';
 return date.toLocaleString(currentLang==='ar'?'ar':(document.documentElement.lang||'en'),{dateStyle:'medium',timeStyle:'short'});
}
function searchApplyLabels(){
 if(!searchState.el)return;
 const input=searchState.input;
 input.placeholder=t('searchPlaceholder');input.setAttribute('aria-label',t('searchTitle'));
 searchState.el.querySelector('#search-title').textContent=t('searchTitle');
 searchState.el.querySelector('.search-close').setAttribute('aria-label',t('searchClose'));
 searchState.el.querySelector('.search-filters').setAttribute('aria-label',t('searchResults'));
 searchState.results.setAttribute('aria-label',t('searchResults'));
 searchState.el.querySelector('#search-note').textContent=t('searchNote');
 searchState.el.querySelector('.search-foot span').textContent=t('searchHint');
}
function searchBuild(){
 if(searchState.el)return;
 const overlay=document.createElement('div');
 overlay.id='global-search';overlay.className='search-overlay';overlay.hidden=true;
 overlay.innerHTML=`<div class="search-dialog" role="dialog" aria-modal="true" aria-labelledby="search-title" aria-describedby="search-note"><div class="search-head"><span class="search-mark" aria-hidden="true">⌕</span><input id="search-input" type="search" autocomplete="off" spellcheck="false" maxlength="80" role="combobox" aria-expanded="true" aria-controls="search-results" aria-autocomplete="list"><button type="button" class="search-close" data-search-close aria-label=""></button></div><h2 id="search-title" class="sr-only"></h2><div class="search-filters" role="group" aria-label=""></div><div id="search-results" class="search-results" role="listbox" aria-label=""></div><p id="search-note" class="search-note"></p><div class="search-foot"><span></span><span><kbd>↑</kbd> <kbd>↓</kbd> <kbd>Enter</kbd> <kbd>Esc</kbd></span></div></div>`;
 document.body.appendChild(overlay);
 searchState.el=overlay;searchState.input=overlay.querySelector('#search-input');searchState.results=overlay.querySelector('#search-results');
 overlay.addEventListener('click',searchClick);
 overlay.addEventListener('keydown',searchKeydown);
 searchState.input.addEventListener('input',searchSchedule);
}
function searchRenderFilters(){
 if(!searchState.el)return;
 searchState.el.querySelector('.search-filters').innerHTML=SEARCH_TYPES.map(type=>`<button type="button" class="search-chip" data-search-type="${type}" aria-pressed="${searchState.type===type}">${esc(t(SEARCH_LABEL[type]))}</button>`).join('');
}
function searchIdleHtml(){
 const recent=searchState.recent;
 const recentHtml=recent.length?`<div class="search-recent"><div class="search-recent-head"><span>${esc(t('searchRecent'))}</span><button type="button" data-search-clear>${esc(t('searchClearRecent'))}</button></div><div class="search-recent-list">${recent.map(value=>`<button type="button" data-recent="${esc(value)}">${esc(value)}</button>`).join('')}</div></div>`:'';
 return `${recentHtml}<div class="search-empty"><strong>${esc(t('searchMin'))}</strong><p>${esc(t('searchNote'))}</p></div>`;
}
function searchItemHtml(item,index){
 const type=item.type;
 let title,subtitle;
 if(type==='match'){
  title=`${esc(teamName(item.home))} <span class="search-vs">vs</span> ${esc(teamName(item.away))}`;
  subtitle=[leagueName({league:item.league}),item.kickoff?searchWhen(item.kickoff):'',label(item.status)].filter(Boolean).join(' · ');
 }else{
  title=esc(type==='team'?teamName(item.name):type==='league'?leagueName({league:item.name}):(item.name||''));
  subtitle=[item.country,type==='team'?t('searchTeams'):type==='league'?t('searchLeagues'):t('searchPlayers')].filter(Boolean).join(' · ');
 }
 const active=index===searchState.active;
 return `<button type="button" class="search-result${active?' is-active':''}" role="option" id="search-opt-${index}" aria-selected="${active}" data-search-index="${index}"><span class="search-ico" aria-hidden="true">${SEARCH_ICON[type]||'•'}</span><span class="search-copy"><strong>${title}</strong><small>${esc(subtitle)}</small></span><span class="search-enter" aria-hidden="true">↵</span></button>`;
}
function searchRenderResults(){
 if(!searchState.el)return;
 const results=searchState.results,query=searchState.query.trim();
 if(searchState.error){
  results.innerHTML=`<div class="search-empty"><strong>${esc(t('searchError'))}</strong><p>${esc(searchState.error)}</p><button type="button" class="search-seeall" data-search-retry>${esc(t('searchRetry'))}</button></div>`;
  searchState.visible=[];return;
 }
 if(searchState.loading){
  results.innerHTML='<div class="search-skel" aria-hidden="true"><span></span><span></span><span></span></div>';
  searchState.visible=[];return;
 }
 if(query.length<2){
  results.innerHTML=searchIdleHtml();searchState.visible=[];return;
 }
 if(!searchState.items.length){
  results.innerHTML=`<div class="search-empty"><strong>${esc(t('searchEmpty').replace('{q}',query))}</strong><p>${esc(t('searchNote'))}</p></div>`;
  searchState.visible=[];return;
 }
 const groups={};
 for(const item of searchState.items){if(!groups[item.type])groups[item.type]=[];groups[item.type].push(item);}
 const visible=[];let html='';
 for(const type of SEARCH_GROUP_ORDER){
  const list=groups[type]||[];if(!list.length)continue;
  const cap=searchState.type==='all'?SEARCH_GROUP_CAP:list.length;
  html+=`<div class="search-group" role="presentation"><span>${esc(t(SEARCH_LABEL[type]))}</span><span>${list.length}</span></div>`;
  for(const item of list.slice(0,cap)){html+=searchItemHtml(item,visible.length);visible.push(item);}
  if(list.length>cap)html+=`<button type="button" class="search-seeall" data-search-type="${type}">${esc(t('searchSeeAll').replace('{n}',list.length))}</button>`;
 }
 searchState.visible=visible;
 if(searchState.active>=visible.length)searchState.active=-1;
 results.innerHTML=html;
}
async function searchRun(){
 const query=searchState.query.trim();
 if(query.length<2){searchState.items=[];searchState.loading=false;searchState.error='';searchState.active=-1;searchRenderResults();return;}
 const seq=++searchState.seq;
 if(searchState.controller)searchState.controller.abort();
 searchState.controller=new AbortController();
 searchState.loading=true;searchState.error='';searchState.active=-1;searchRenderResults();
 try{
  const response=await fetch(`/api/search?q=${encodeURIComponent(query)}&type=${searchState.type}&limit=50`,{signal:searchState.controller.signal});
  const data=await response.json();
  if(!response.ok)throw Error(data.error||t('searchError'));
  if(seq!==searchState.seq)return;
  searchState.items=Array.isArray(data.items)?data.items:[];searchState.loading=false;
 }catch(error){
  if(error.name==='AbortError'||seq!==searchState.seq)return;
  searchState.loading=false;searchState.error=error.message||t('searchError');
 }
 if(seq===searchState.seq)searchRenderResults();
}
function searchSchedule(){
 searchState.query=searchState.input.value;
 clearTimeout(searchState.timer);
 if(searchState.query.trim().length<2){
  searchState.seq++;if(searchState.controller)searchState.controller.abort();
  searchState.items=[];searchState.loading=false;searchState.error='';searchState.active=-1;searchRenderResults();return;
 }
 searchState.timer=setTimeout(searchRun,220);
}
function searchSetActive(index){
 const total=searchState.visible.length;if(!total)return;
 searchState.active=(index+total)%total;
 searchState.results.querySelectorAll('[data-search-index]').forEach(button=>{
  const on=Number(button.dataset.searchIndex)===searchState.active;
  button.classList.toggle('is-active',on);button.setAttribute('aria-selected',on?'true':'false');
 });
 const current=searchState.results.querySelector(`[data-search-index="${searchState.active}"]`);
 if(current){searchState.input.setAttribute('aria-activedescendant',current.id);current.scrollIntoView({block:'nearest'});}
}
function searchOpenProfile(type,id){
 if(window.KoooraDirectory){window.KoooraDirectory.open(type,id);return;}
 if(typeof openCatalogProfile==='function'){openCatalogProfile(type,id);return;}
 loadView('/views/directory.js',()=>{if(window.KoooraDirectory)window.KoooraDirectory.open(type,id);else if(typeof openCatalogProfile==='function')openCatalogProfile(type,id);},()=>{});
}
function searchOpenItem(item){
 if(!item)return;
 searchRemember(searchState.query);
 searchClose();
 if(item.type==='match'){openMatchDetail(item.id);return;}
 if(item.type==='team'){if(window.KoooraTeamOpen)window.KoooraTeamOpen(item.id);else searchOpenProfile('team',item.id);return;}
 if(item.type==='league'){const slug=typeof LEAGUE_NAME_TO_SLUG!=='undefined'?LEAGUE_NAME_TO_SLUG[item.name]:null;openLeagueView(slug||item.name);return;}
 searchOpenProfile('player',item.id);
}
function searchClick(event){
 const target=event.target;
 if(target.closest('[data-search-close]')||target===searchState.el){searchClose();return;}
 const type=target.closest('[data-search-type]');
 if(type){
  searchState.type=type.dataset.searchType;searchRenderFilters();searchState.input.focus();
  if(searchState.query.trim().length>=2)searchRun();else searchRenderResults();
  return;
 }
 const recent=target.closest('[data-recent]');
 if(recent){searchState.input.value=recent.dataset.recent;searchState.query=searchState.input.value;searchState.input.focus();searchRun();return;}
 if(target.closest('[data-search-clear]')){searchState.recent=[];searchSaveRecent();searchRenderResults();return;}
 if(target.closest('[data-search-retry]')){searchRun();return;}
 const option=target.closest('[data-search-index]');
 if(option)searchOpenItem(searchState.visible[Number(option.dataset.searchIndex)]);
}
function searchTrap(event){
 const nodes=[...searchState.el.querySelectorAll('button,input,[href],[tabindex]:not([tabindex="-1"])')].filter(node=>!node.disabled&&node.offsetParent!==null);
 if(!nodes.length)return;
 const first=nodes[0],last=nodes[nodes.length-1];
 if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
 else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
}
function searchKeydown(event){
 if(event.key==='Escape'){event.preventDefault();searchClose();return;}
 if(event.key==='Tab'){searchTrap(event);return;}
 if(event.target!==searchState.input)return;
 if(event.key==='ArrowDown'){event.preventDefault();searchSetActive(searchState.active+1);return;}
 if(event.key==='ArrowUp'){event.preventDefault();searchSetActive(searchState.active-1);return;}
 if(event.key==='Enter'){event.preventDefault();const item=searchState.visible[searchState.active]||searchState.visible[0];if(item)searchOpenItem(item);}
}
async function searchOpen(){
 await searchEnsureCss();
 searchBuild();
 if(searchState.open){searchState.input.focus();searchState.input.select();return;}
 searchState.returnFocus=document.activeElement;
 searchState.el.hidden=false;searchState.open=true;document.body.classList.add('search-open');
 searchApplyLabels();searchRenderFilters();
 searchState.input.focus();searchState.input.select();
 if(searchState.query.trim().length>=2&&!searchState.items.length&&!searchState.loading&&!searchState.error)searchRun();
 else searchRenderResults();
}
function searchClose(){
 if(!searchState.open)return;
 searchState.open=false;searchState.el.hidden=true;document.body.classList.remove('search-open');
 if(searchState.controller)searchState.controller.abort();
 clearTimeout(searchState.timer);
 const target=searchState.returnFocus;
 if(target&&document.contains(target)&&typeof target.focus==='function')target.focus();
}
function searchRefresh(){
 if(!searchState.open)return;
 searchApplyLabels();searchRenderFilters();searchRenderResults();
}
window.KoooraSearch={open:searchOpen,close:searchClose,refresh:searchRefresh};
