/* KOOORA PRO — Stage 5 club hub. Lazily loaded by openTeamHub()
   in app.js the first time a club page is opened (never part of the
   initial payload; see packages/config/performance-budget.json).
   Renders #club-hub from /api/teams/{id}/hub only: the payload has
   no coach field and the news payload has no team linkage, so there
   is no coach line and no news tab — nothing is invented. A
   Transfers tab appears only when /api/hub/transfers actually
   returns records for this club. Squad members are grouped by
   position group when the stored records carry positions. */
Object.assign(dict.en,{hubOverview:'Overview',hubSquadTab:'Squad',hubFixturesTab:'Fixtures',hubTransfersTab:'Transfers',hubPlayed:'Played',hubWon:'Won',hubDrawn:'Drawn',hubLost:'Lost',hubGoals:'Goals',hubPoints:'Points',hubRecentForm:'Recent form',hubVenue:'Venue',hubFounded:'Founded',hubTopScorers:'Top scorers (stored data)',hubSources:'Sources',hubNoFixtures:'No upcoming fixtures stored.',hubNoResults:'No stored results.',posGK:'Goalkeepers',posDF:'Defenders',posMF:'Midfielders',posFW:'Forwards',posOther:'Other',hubAge:'Age',ttPermanent:'Permanent',ttLoan:'Loan',ttFree:'Free transfer',ttUnknown:'Undisclosed',hubNoTransfers:'No transfer records for this club yet.'});
Object.assign(dict.ar,{hubOverview:'نظرة عامة',hubSquadTab:'التشكيلة',hubFixturesTab:'المباريات القادمة',hubTransfersTab:'الانتقالات',hubPlayed:'مباريات',hubWon:'فوز',hubDrawn:'تعادل',hubLost:'خسارة',hubGoals:'الأهداف',hubPoints:'نقاط',hubRecentForm:'آخر النتائج',hubVenue:'الملعب',hubFounded:'سنة التأسيس',hubTopScorers:'الهدافون (من البيانات المخزنة)',hubSources:'المصادر',hubNoFixtures:'لا توجد مباريات قادمة مخزنة.',hubNoResults:'لا توجد نتائج مخزنة.',posGK:'حراس المرمى',posDF:'المدافعون',posMF:'لاعبو الوسط',posFW:'المهاجمون',posOther:'أخرى',hubAge:'العمر',ttPermanent:'انتقال دائم',ttLoan:'إعارة',ttFree:'انتقال حر',ttUnknown:'غير معلن',hubNoTransfers:'لا توجد سجلات انتقالات لهذا النادي بعد.'});
const clubHubData={id:'',hub:null,tab:'overview',transfers:null};
const TT_KEYS={permanent:'ttPermanent',loan:'ttLoan',free:'ttFree',unknown:'ttUnknown'};
function thMatchRow(m){return `<div class="match-event"><span>${esc(teamName(m.home))} <b>${m.home_score??'–'} : ${m.away_score??'–'}</b> ${esc(teamName(m.away))}</span><small>${esc(leagueName({league:m.league})||m.league||'')} · ${esc(m.kickoff||'')} · ${esc(label(m.status))}${m.demo?' · '+esc(t('demoBadge')):''}</small></div>`;}
function thAge(dob){if(!dob)return '';const born=new Date(dob);if(isNaN(born))return '';const now=new Date();let age=now.getFullYear()-born.getFullYear();if(now<new Date(now.getFullYear(),born.getMonth(),born.getDate()))age--;return age>0&&age<60?age:'';}
function thPosGroup(p){
 const s=String(p||'').trim().toLowerCase();if(!s)return '';
 if(s==='g'||s==='gk'||s.includes('goalkeeper'))return 'GK';
 if(s.includes('midfield')||s==='m'||['cm','dm','am','lm','rm','cam','cdm'].includes(s))return 'MF';
 if(s==='d'||['cb','lb','rb','lwb','rwb','cd'].includes(s)||s.includes('back')||s.includes('defen'))return 'DF';
 if(s==='f'||['st','cf','lw','rw','ss','fw'].includes(s)||s.includes('forward')||s.includes('striker')||s.includes('wing'))return 'FW';
 return 'OT';
}
function thPlayerHtml(p,teamNameStr){
 const age=thAge(p.date_of_birth);
 // Audit cycle 154: a metadata-only squad member (appearances null)
 // has no persisted lineup/event record, so /api/players/profile
 // errors for them — their name renders as plain text, never as a
 // player-link button into an error state. The gate is != null, not
 // > 0: an events-only scorer (0 appearances) has a working profile.
 const nameHtml=p.appearances!=null?`<button type="button" class="player-link" data-player-link data-player="${esc(p.name||'')}" data-team="${esc(teamNameStr||'')}">${esc(p.name||'')}</button>`:esc(p.name||'');
 return `<div class="hub-player">${p.photo?`<img class="player-photo squad-photo" src="${esc(p.photo)}" alt="" loading="lazy" decoding="async" onerror="this.remove()">`:''}<b>${p.number?esc(p.number)+' · ':''}${nameHtml}</b><span>${esc(p.position||'—')}${p.nationality?' · '+esc(p.nationality):''}${age?' · '+esc(t('hubAge'))+' '+esc(age):''}</span><small>${p.appearances!=null?esc(p.appearances)+' '+esc(t('appsWord'))+' · ':''}${esc(p.source||'')}</small></div>`;
}
function thSquadHtml(hub){
 const squad=hub.squad||[];
 if(!squad.length)return `<p>${esc(hub.squad_note||'')}</p>`;
 const teamNameStr=hub.team&&hub.team.name;
 const groups=new Map();let positioned=0;
 for(const p of squad){const g=thPosGroup(p.position);if(g)positioned++;const key=g||'OT';if(!groups.has(key))groups.set(key,[]);groups.get(key).push(p);}
 if(!positioned)return `<div class="hub-squad">${squad.map(p=>thPlayerHtml(p,teamNameStr)).join('')}</div>`;
 const order=['GK','DF','MF','FW','OT'];const labelFor={GK:'posGK',DF:'posDF',MF:'posMF',FW:'posFW',OT:'posOther'};
 return order.filter(g=>groups.has(g)).map(g=>`<h4 class="pos-group">${esc(t(labelFor[g]))}</h4><div class="hub-squad">${groups.get(g).map(p=>thPlayerHtml(p,teamNameStr)).join('')}</div>`).join('');
}
function thTransfersHtml(){
 const items=clubHubData.transfers||[];
 if(!items.length)return `<p>${esc(t('hubNoTransfers'))}</p>`;
 return items.map(x=>`<div class="match-event"><span><b>${esc(x.player_name||'')}</b> · ${esc(x.from_team||'—')} → ${esc(x.to_team||'—')}</span><small>${esc(x.effective_date||'')} · ${esc(t(TT_KEYS[x.transfer_type]||'ttUnknown'))}${x.source?' · '+esc(x.source):''}</small></div>`).join('');
}
function renderTeamHub(){
 const content=document.querySelector('#club-hub-content');if(!content)return;
 const hub=clubHubData.hub;if(!hub)return;
 const team=hub.team||{},meta=team.metadata||{},s=hub.stats||{};
 const form=(s.form||[]).map(f=>`<span class="hub-form hub-form-${esc(f)}">${esc(f)}</span>`).join(' ');
 const overview=`<div class="hub-stats"><div><b>${esc(s.played??0)}</b><span>${esc(t('hubPlayed'))}</span></div><div><b>${esc(s.won??0)}</b><span>${esc(t('hubWon'))}</span></div><div><b>${esc(s.drawn??0)}</b><span>${esc(t('hubDrawn'))}</span></div><div><b>${esc(s.lost??0)}</b><span>${esc(t('hubLost'))}</span></div><div><b>${esc(s.goals_for??0)}:${esc(s.goals_against??0)}</b><span>${esc(t('hubGoals'))}</span></div><div><b>${esc(s.points??0)}</b><span>${esc(t('hubPoints'))}</span></div></div>${form?`<p>${esc(t('hubRecentForm'))}: ${form}</p>`:''}${meta.venue?`<p>${esc(t('hubVenue'))}: <b>${esc(meta.venue)}</b>${meta.venue_location?` · ${esc(meta.venue_location)}`:''}</p>`:''}${meta.formed_year?`<p>${esc(t('hubFounded'))}: <b>${esc(meta.formed_year)}</b></p>`:''}${(hub.top_scorers||[]).length?`<h4>${esc(t('hubTopScorers'))}</h4>${hub.top_scorers.map(x=>`<div class="match-event"><span>${esc(x.player)}</span><b>${esc(x.goals)}</b></div>`).join('')}`:''}<small>${esc(hub.stats_scope||'')}</small>`;
 const fixtures=(hub.fixtures||[]).length?hub.fixtures.map(thMatchRow).join(''):`<p>${esc(t('hubNoFixtures'))}</p>`;
 const results=(hub.results||[]).length?hub.results.map(thMatchRow).join(''):`<p>${esc(t('hubNoResults'))}</p>`;
 const tabs=[['overview','hubOverview'],['squad','hubSquadTab'],['fixtures','hubFixturesTab'],['results','tabResults']];
 const panels={overview,squad:thSquadHtml(hub),fixtures,results};
 if(clubHubData.transfers&&clubHubData.transfers.length){tabs.push(['transfers','hubTransfersTab']);panels.transfers=thTransfersHtml();}
 if(!panels[clubHubData.tab])clubHubData.tab='overview';
 content.innerHTML=`<div class="profile-head"><div><div class="eyebrow">CLUB HUB</div><h3>${team.logo?`<img class="team-logo" src="${esc(team.logo)}" alt="" loading="lazy" onerror="this.remove()">`:''}${esc(teamName(team.name))}</h3><small>${esc(team.country||'')}${(hub.sources||[]).length?' · '+esc(t('hubSources'))+': '+hub.sources.map(esc).join(', '):''}${hub.generated_at?' · '+esc(t('generatedWord'))+': '+esc(new Date(hub.generated_at*1000).toLocaleString(document.documentElement.lang,{dateStyle:'medium',timeStyle:'short'})):''}</small></div><button type="button" id="club-hub-close">${esc(t('close'))}</button></div><div class="hub-tabs" role="tablist">${tabs.map(([id,key])=>`<button type="button" class="hub-tab${clubHubData.tab===id?' is-active':''}" data-hub-tab="${id}">${esc(t(key))}</button>`).join('')}</div>${tabs.map(([id])=>`<div class="hub-panel" data-hub-panel="${id}"${clubHubData.tab===id?'':' hidden'}>${panels[id]}</div>`).join('')}`;
}
async function thLoadTransfers(teamId){
 try{
  const r=await fetch('/api/hub/transfers?team_id='+encodeURIComponent(teamId)+'&limit=20');
  if(!r.ok)return;const d=await r.json();
  if(clubHubData.id!==String(teamId))return;
  clubHubData.transfers=Array.isArray(d.items)?d.items:[];
  if(clubHubData.transfers.length)renderTeamHub();
 }catch(_){/* transfers tab simply stays hidden */}
}
async function openTeam(teamId){
 clubHubData.id=String(teamId);clubHubData.tab='overview';clubHubData.transfers=null;
 const content=document.querySelector('#club-hub-content');if(!content)return;
 try{
  const r=await fetch('/api/teams/'+encodeURIComponent(teamId)+'/hub');
  const d=await r.json();if(!r.ok)throw Error(d.error||'Club hub unavailable');
  if(clubHubData.id!==String(teamId))return;
  clubHubData.hub=d.item;
  renderTeamHub();
  thLoadTransfers(clubHubData.hub.team&&clubHubData.hub.team.id?clubHubData.hub.team.id:teamId);
 }catch(error){content.innerHTML=errorStateHtml(t('hubError')+' '+error.message,'hub');}
}
const hubContentEl=document.querySelector('#club-hub-content');
if(hubContentEl){
 hubContentEl.addEventListener('click',event=>{
  if(event.target.closest('#club-hub-close')){const section=document.querySelector('#club-hub');if(section)section.hidden=true;hubContentEl.innerHTML='';clubHubData.hub=null;return;}
  const tab=event.target.closest('[data-hub-tab]');
  if(tab){clubHubData.tab=tab.dataset.hubTab;renderTeamHub();}
 });
}
window.KoooraTeam={open:openTeam,refresh:()=>{if(clubHubData.hub)renderTeamHub();}};
