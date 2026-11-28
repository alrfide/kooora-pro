/* KOOORA PRO — Stage 6 transfers page. Lazily loaded by
   loadTransfersView() in app.js when the #transfers section
   approaches the viewport (never part of the initial payload;
   see packages/config/performance-budget.json). The only source
   is the recorded transfer ledger (/api/hub/transfers): player,
   from/to clubs, type, effective date and source. The ledger
   schema has no fee field, so no fee is ever shown. An empty
   ledger renders an honest empty state — no invented deals. */
Object.assign(dict.en,{transfersNote:'Every recorded move between clubs — permanent deals, loans and free transfers, reviewed by our editors before anything is listed.',transfersEmpty:'No transfer records yet. Deals appear here once they are recorded and reviewed by the KOOORA PRO editors.',transfersNoMatch:'No recorded transfers match these filters.',transfersSearch:'Search player',transfersAllTypes:'All types',transfersAllTeams:'All clubs',transfersPlayer:'Player',transfersFrom:'From',transfersTo:'To',transfersType:'Type',transfersDate:'Date',transferType_permanent:'Permanent',transferType_loan:'Loan',transferType_free:'Free transfer',transferType_unknown:'Undisclosed'});
Object.assign(dict.ar,{transfersNote:'كل انتقال مسجل بين الأندية — صفقات دائمة وإعارات وانتقالات حرة، يراجعها محررونا قبل إدراج أي صفقة.',transfersEmpty:'لا توجد سجلات انتقالات بعد. تظهر الصفقات هنا بمجرد تسجيلها ومراجعتها من محرري كووورة برو.',transfersNoMatch:'لا توجد انتقالات مسجلة مطابقة لهذه المرشحات.',transfersSearch:'ابحث عن لاعب',transfersAllTypes:'كل الأنواع',transfersAllTeams:'كل الأندية',transfersPlayer:'اللاعب',transfersFrom:'من',transfersTo:'إلى',transfersType:'النوع',transfersDate:'التاريخ',transferType_permanent:'انتقال دائم',transferType_loan:'إعارة',transferType_free:'انتقال حر',transferType_unknown:'غير معلن'});
const transfersData={items:null,err:false,type:'',team:'',q:''};
function transfersApplyFilters(items,f){
 const q=String(f.q||'').trim().toLowerCase();
 return (items||[]).filter(x=>{
  if(!x)return false;
  if(f.type&&x.transfer_type!==f.type)return false;
  if(f.team&&x.from_team!==f.team&&x.to_team!==f.team)return false;
  if(q&&!String(x.player_name||'').toLowerCase().includes(q))return false;
  return true;
 });
}
function transfersTypes(items){const s=[];for(const x of items||[])if(x&&x.transfer_type&&!s.includes(x.transfer_type))s.push(x.transfer_type);return s;}
function transfersTeams(items){
 const s=[];
 for(const x of items||[])for(const tm of [x&&x.from_team,x&&x.to_team])if(tm&&!s.includes(tm))s.push(tm);
 return s.sort((a,b)=>a.localeCompare(b));
}
function transfersTypeLabel(v){const k='transferType_'+(v||'unknown');const label=t(k);return label===k?(v||'—'):label;}
function transfersHeadHtml(){
 return `<div class="section-head"><div><div class="eyebrow">TRANSFER CENTRE</div><h2>${esc(t('transfers'))}</h2></div></div><p class="fan-note">${esc(t('transfersNote'))}</p>`;
}
function transfersFiltersHtml(){
 const items=transfersData.items||[];
 const typeOpts=[`<option value="">${esc(t('transfersAllTypes'))}</option>`]
  .concat(transfersTypes(items).map(v=>`<option value="${esc(v)}"${transfersData.type===v?' selected':''}>${esc(transfersTypeLabel(v))}</option>`)).join('');
 const teamOpts=[`<option value="">${esc(t('transfersAllTeams'))}</option>`]
  .concat(transfersTeams(items).map(v=>`<option value="${esc(v)}"${transfersData.team===v?' selected':''}>${esc(teamName(v))}</option>`)).join('');
 return `<div class="feed-filters"><select id="transfers-type" aria-label="${esc(t('transfersType'))}">${typeOpts}</select><select id="transfers-team" aria-label="${esc(t('transfersAllTeams'))}">${teamOpts}</select><input id="transfers-q" type="search" autocomplete="off" placeholder="${esc(t('transfersSearch'))}" aria-label="${esc(t('transfersSearch'))}" value="${esc(transfersData.q)}"></div>`;
}
function transfersResultsHtml(){
 const items=transfersData.items;
 if(transfersData.err)return errorStateHtml('','transfers');
 if(!items)return linesSkeletonHtml(3);
 if(!items.length)return `<div class="empty-state"><h3>${esc(t('transfers'))}</h3><p>${esc(t('transfersEmpty'))}</p></div>`;
 const rows=transfersApplyFilters(items,transfersData);
 if(!rows.length)return `<div class="empty-state"><p>${esc(t('transfersNoMatch'))}</p><button type="button" class="btn btn-ghost" data-transfers-clear>${esc(t('feedClear'))}</button></div>`;
 return `<div class="table-scroll"><table class="standings-table"><thead><tr><th>${esc(t('transfersPlayer'))}</th><th>${esc(t('transfersFrom'))}</th><th>${esc(t('transfersTo'))}</th><th>${esc(t('transfersType'))}</th><th>${esc(t('transfersDate'))}</th><th>${esc(t('sourceWord'))}</th></tr></thead><tbody>${rows.map(x=>`<tr><td><button type="button" class="player-link" data-player-link data-player="${esc(x.player_name||'')}" data-team="${esc(x.to_team||x.from_team||'')}">${esc(x.player_name||'')}</button></td><td>${esc(x.from_team?teamName(x.from_team):'—')}</td><td>${esc(x.to_team?teamName(x.to_team):'—')}</td><td><span class="chip">${esc(transfersTypeLabel(x.transfer_type))}</span></td><td>${esc(x.effective_date||'')}</td><td>${esc(x.source||'')}</td></tr>`).join('')}</tbody></table></div>`;
}
function renderTransfers(){
 const root=document.querySelector('#transfers-root');if(!root)return;
 root.innerHTML=transfersHeadHtml()+transfersFiltersHtml()+`<div id="transfers-results">${transfersResultsHtml()}</div>`;
}
function renderTransfersResults(){
 const box=document.querySelector('#transfers-results');
 if(box)box.innerHTML=transfersResultsHtml();
}
async function loadTransfers(){
 try{
  const d=await fetchShared('transfers','/api/hub/transfers?limit=100');
  transfersData.items=Array.isArray(d.items)?d.items:[];transfersData.err=false;
 }catch(e){transfersData.err=true;}
 renderTransfers();
}
function mountTransfers(force){
 const root=document.querySelector('#transfers-root');if(!root)return;
 if(transfersData.items&&!force&&!transfersData.err){renderTransfers();return;}
 if(!transfersData.items)renderTransfers();
 loadTransfers();
}
const transfersRootEl=document.querySelector('#transfers-root');
if(transfersRootEl){
 transfersRootEl.addEventListener('change',event=>{
  if(event.target.id==='transfers-type'){transfersData.type=event.target.value;renderTransfersResults();}
  else if(event.target.id==='transfers-team'){transfersData.team=event.target.value;renderTransfersResults();}
 });
 transfersRootEl.addEventListener('input',event=>{
  if(event.target.id==='transfers-q'){transfersData.q=event.target.value;renderTransfersResults();}
 });
 transfersRootEl.addEventListener('click',event=>{
  if(event.target.closest('[data-transfers-clear]')){transfersData.type='';transfersData.team='';transfersData.q='';renderTransfers();}
 });
}
window.KoooraTransfers={mount:mountTransfers,refresh:()=>{if(transfersData.items||transfersData.err)renderTransfers();}};
