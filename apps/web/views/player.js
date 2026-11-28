/* KOOORA PRO — Stage 5 player profile. Lazily loaded by
   loadPlayerProfile() in app.js the first time a player is opened
   (never part of the initial payload; see
   packages/config/performance-budget.json). Season facts come from
   /api/players/profile (persisted lineups and events only); the
   header's photo, nationality and date of birth come from the
   canonical hub record (/api/hub/players?q=) when the same player
   is stored there, and the career path from the real transfer
   timeline (/api/hub/transfers?player_id=). No source anywhere in
   the product carries a market value, so none is shown. Without a
   stored photo the header falls back to an initials avatar — never
   a stock image. */
Object.assign(dict.en,{pfCareer:'Career path',pfNoCareer:'No transfer records stored for this player yet.',pfAge:'Age',pfPermanent:'Permanent',pfLoan:'Loan',pfFree:'Free transfer',pfUnknown:'Undisclosed'});
Object.assign(dict.ar,{pfCareer:'المسيرة الاحترافية',pfNoCareer:'لا توجد سجلات انتقالات محفوظة لهذا اللاعب بعد.',pfAge:'العمر',pfPermanent:'انتقال دائم',pfLoan:'إعارة',pfFree:'انتقال حر',pfUnknown:'غير معلن'});
const playerViewData={name:'',team:'',profile:null,attrs:null,transfers:null};
const PF_TT={permanent:'pfPermanent',loan:'pfLoan',free:'pfFree',unknown:'pfUnknown'};
function pfAge(dob){if(!dob)return '';const born=new Date(dob);if(isNaN(born))return '';const now=new Date();let age=now.getFullYear()-born.getFullYear();if(now<new Date(now.getFullYear(),born.getMonth(),born.getDate()))age--;return age>0&&age<60?age:'';}
function pfInitials(name){return String(name||'?').split(/\s+/).filter(Boolean).slice(0,2).map(w=>w[0]).join('').toUpperCase()||'?';}
function renderPlayerProfile(){
 const box=document.querySelector('#profile-detail');if(!box)return;
 const d=playerViewData.profile;if(!d)return;
 const attrs=playerViewData.attrs||{};
 const totals=d.totals||{};
 const age=pfAge(attrs.date_of_birth);
 const chips=[attrs.nationality,age?`${t('pfAge')} ${age}`:'',attrs.date_of_birth||''].filter(Boolean).map(x=>`<span class="chip">${esc(x)}</span>`).join('');
 const transfers=playerViewData.transfers;
 const career=transfers===null?'':`<h4>${esc(t('pfCareer'))}</h4>${transfers.length?transfers.map(x=>`<div class="match-event"><span>${esc(x.from_team||'—')} → ${esc(x.to_team||'—')}</span><small>${esc(x.effective_date||'')} · ${esc(t(PF_TT[x.transfer_type]||'pfUnknown'))}${x.source?' · '+esc(x.source):''}</small></div>`).join(''):`<p>${esc(t('pfNoCareer'))}</p>`}`;
 box.innerHTML=`<div class="match-detail-head"><div class="pf-head">${attrs.photo?`<img class="player-photo" src="${esc(attrs.photo)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:`<span class="player-avatar" aria-hidden="true">${esc(pfInitials(d.player))}</span>`}<div><div class="eyebrow">${esc(t('playerProfile'))} · ${esc(d.source||'')}</div><h3>${esc(d.player)}${d.number?` #${esc(d.number)}`:''}</h3><small>${esc(teamName(d.team||attrs.team||''))} · ${esc(attrs.position||d.position||'—')}</small>${chips?`<div class="chip-row">${chips}</div>`:''}</div></div><button type="button" class="btn btn-ghost" data-pf-close>${esc(t('close'))}</button></div><div class="hub-stats"><div><b>${esc(totals.appearances??0)}</b><span>${esc(t('appsWord'))}</span></div><div><b>${esc(totals.starts??0)}</b><span>${esc(t('startsWord'))}</span></div><div><b>${esc(totals.goals??0)}</b><span>${esc(t('goalsWord'))}</span></div><div><b>${esc(totals.assists??0)}</b><span>${esc(t('assistsWord'))}</span></div><div><b>${esc(totals.yellow_cards??0)}</b><span>${esc(t('yellowWord'))}</span></div><div><b>${esc(totals.red_cards??0)}</b><span>${esc(t('redWord'))}</span></div></div>${(d.history||[]).slice(0,10).map(h=>`<div class="match-event"><span>${esc(teamName(h.home||''))} <b>${h.home_score??'–'} : ${h.away_score??'–'}</b> ${esc(teamName(h.away||''))}</span><small>${esc(leagueName({league:h.league}))} · ${esc(h.role||'')}${h.rating?` · ★ ${esc(h.rating)} (model v1.0)`:''}${(h.events||[]).map(e=>` · ${esc(e.type)}${e.minute==null?'':' '+esc(e.minute)+'′'}`).join('')}</small></div>`).join('')}${career}<small>${esc(t('playerCoverage').replace('{a}',esc(d.coverage?.matches_with_player_data??'—')).replace('{b}',esc(d.coverage?.finished_matches??'—')))} ${esc(t('notSupplied'))}: ${esc((d.unavailable||[]).join('; '))}</small>`;
}
async function openPlayer(name,team){
 playerViewData.name=name||'';playerViewData.team=team||'';playerViewData.profile=null;playerViewData.attrs=null;playerViewData.transfers=null;
 const box=document.querySelector('#profile-detail');if(!box)return;
 try{
  const [profileRes,hubRes]=await Promise.all([
   fetch('/api/players/profile?player='+encodeURIComponent(name)+(team?'&team='+encodeURIComponent(team):'')),
   fetch('/api/hub/players?q='+encodeURIComponent(name)+'&limit=10').catch(()=>null)
  ]);
  const d=await profileRes.json();
  if(!profileRes.ok)throw Error(d.error||'Profile unavailable');
  if(playerViewData.name!==name)return;
  playerViewData.profile=d;
  if(hubRes&&hubRes.ok){
   try{
    const hubData=await hubRes.json();
    const match=(hubData.items||[]).find(x=>String(x.display_name||'').trim().toLowerCase()===String(name).trim().toLowerCase());
    if(match){
     playerViewData.attrs=match.attributes||{};
     /* Career path from the transfers list endpoint filtered by
        player_id (the by-id hub profile route is not used: it does
        not answer in the current gateway — see stage report). */
     fetch('/api/hub/transfers?player_id='+encodeURIComponent(match.id)+'&limit=50').then(r=>r.ok?r.json():null).then(listData=>{
      if(!listData||playerViewData.name!==name)return;
      playerViewData.transfers=Array.isArray(listData.items)?listData.items:[];
      renderPlayerProfile();
     }).catch(()=>{});
    }
   }catch(_){/* canonical extras are additive */}
  }
  renderPlayerProfile();
 }catch(error){box.innerHTML=errorStateHtml(error.message,'playerProfile');}
}
const profileDetailEl=document.querySelector('#profile-detail');
if(profileDetailEl){
 profileDetailEl.addEventListener('click',event=>{
  if(event.target.closest('[data-pf-close]')){profileDetailEl.hidden=true;profileDetailEl.innerHTML='';playerViewData.profile=null;}
 });
}
retryActions.playerProfile=()=>{if(playerViewData.name)openPlayer(playerViewData.name,playerViewData.team);};
window.KoooraPlayer={open:openPlayer,refresh:()=>{if(playerViewData.profile)renderPlayerProfile();}};
