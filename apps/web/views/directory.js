/* KOOORA PRO — Overhaul Stage 3: lazy directory module.
   Moved out of app.js so the boot bundle shrinks and the canonical profile
   view can be reused by global search. Loaded when #directory approaches the
   viewport (or when a search result needs a canonical profile). The catalogue
   endpoints are the only source; nothing here invents a record. */
Object.assign(dict.en,{directoryLoading:'Loading catalogue…',directoryEmpty:'No matching imported catalogue records.',directoryError:'The catalogue is unavailable right now.',directoryProfile:'PROFILE',directoryTeam:'Club',directoryLeague:'Competition',directoryPlayer:'Player',directoryClose:'Close',directoryRecordedGoals:'Recorded goals',directorySources:'Sources',directoryNoSources:'No linked source provenance is recorded for this profile.',directoryStoredMatches:'Stored matches',directorySourceRecords:'source records',directoryStored:'stored'});
Object.assign(dict.ar,{directoryLoading:'جارٍ تحميل الدليل…',directoryEmpty:'لا توجد سجلات مستوردة مطابقة في الدليل.',directoryError:'الدليل غير متاح الآن.',directoryProfile:'ملف',directoryTeam:'نادٍ',directoryLeague:'بطولة',directoryPlayer:'لاعب',directoryClose:'إغلاق',directoryRecordedGoals:'الأهداف المسجلة',directorySources:'المصادر',directoryNoSources:'لا توجد بيانات مصدر مرتبطة بهذا الملف.',directoryStoredMatches:'المباريات المخزنة',directorySourceRecords:'سجل مصدر',directoryStored:'مخزن'});
const directoryResults=document.querySelector('#directory-results');
function directoryKind(type){const singular=String(type||'').replace(/s$/,'');return singular==='team'||singular==='league'||singular==='player'?singular:'team';}
function directoryLabel(kind){return t(kind==='team'?'directoryTeam':kind==='league'?'directoryLeague':'directoryPlayer');}
function directoryName(kind,item){return kind==='team'?teamName(item.name):kind==='league'?leagueName({league:item.name}):item.name;}
async function searchDirectory(){
 if(!directoryResults)return;
 directoryResults.textContent=t('directoryLoading');
 const typeEl=document.querySelector('#directory-type'),queryEl=document.querySelector('#directory-query');
 const type=typeEl?typeEl.value:'teams',query=queryEl?queryEl.value.trim():'';
 try{
  const response=await fetch(`/api/catalog/${type}?q=${encodeURIComponent(query)}&limit=50`);
  const data=await response.json();
  if(!response.ok)throw Error(data.error||t('directoryError'));
  directoryResults.innerHTML=(data.items||[]).length?data.items.map(item=>`<button class="directory-card" type="button" data-profile-type="${esc(type)}" data-profile-id="${esc(item.id)}"><strong>${esc(type==='teams'?teamName(item.name):type==='leagues'?leagueName({league:item.name}):item.name)}</strong><small>${esc(item.country||item.kind||t('directoryStored'))}</small></button>`).join(''):`<p class="state">${esc(t('directoryEmpty'))}</p>`;
 }catch(error){directoryResults.innerHTML=errorStateHtml(error.message,'directory');}
}
retryActions.directory=()=>searchDirectory();
async function openCatalogProfile(type,id){
 const target=document.querySelector('#profile-detail');if(!target)return;
 const kind=directoryKind(type);
 target.hidden=false;target.innerHTML=linesSkeletonHtml(1);target.scrollIntoView({behavior:'smooth',block:'nearest'});
 try{
  const response=await fetch(`/api/catalog/${kind}s/${encodeURIComponent(id)}`);
  const data=await response.json();
  if(!response.ok)throw Error(data.error||t('directoryError'));
  const item=data.item,matches=item.matches||[],sources=item.sources||[];
  target.innerHTML=`<div class="profile-head"><div><div class="eyebrow">${esc(t('directoryProfile'))} · ${esc(directoryLabel(kind))}</div><h3>${esc(directoryName(kind,item))}</h3><small>${esc(item.data_status||t('directoryStored'))} · ${sources.length} ${esc(t('directorySourceRecords'))}</small></div><button type="button" id="profile-close">${esc(t('directoryClose'))}</button></div>${item.recorded_goals!==undefined?`<p>${esc(t('directoryRecordedGoals'))}: <strong>${esc(item.recorded_goals)}</strong></p><small>${esc(item.statistics_note||'')}</small>`:''}${sources.length?`<p>${esc(t('directorySources'))}: ${sources.map(x=>esc(x.source)).join(', ')}</p>`:`<p>${esc(t('directoryNoSources'))}</p>`}${matches.length?`<h4>${esc(t('directoryStoredMatches'))}</h4><div class="profile-matches">${matches.map(m=>`<div>${esc(teamName(m.home))} <b>${m.home_score??'–'} : ${m.away_score??'–'}</b> ${esc(teamName(m.away))} <small>${esc(label(m.status))}</small></div>`).join('')}</div>`:''}`;
 }catch(error){
  retryActions.directoryProfile=()=>openCatalogProfile(type,id);
  target.innerHTML=errorStateHtml(error.message,'directoryProfile');
 }
}
document.querySelector('#directory-search')?.addEventListener('click',searchDirectory);
document.querySelector('#directory-query')?.addEventListener('keydown',event=>{if(event.key==='Enter')searchDirectory();});
document.querySelector('#directory-type')?.addEventListener('change',searchDirectory);
directoryResults?.addEventListener('click',event=>{const card=event.target.closest('[data-profile-id]');if(card)openCatalogProfile(card.dataset.profileType,card.dataset.profileId);});
document.querySelector('#profile-detail')?.addEventListener('click',event=>{if(event.target.id==='profile-close')event.currentTarget.hidden=true;});
let directoryMounted=false;
function mountDirectory(){if(directoryMounted)return;directoryMounted=true;searchDirectory();}
window.KoooraDirectory={mount:mountDirectory,open:openCatalogProfile};
