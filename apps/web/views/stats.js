/* KOOORA PRO — Stage 6 statistics extras. Lazily loaded by
   loadStatsExtras() in app.js (never part of the initial
   payload). Adds two panels to the directory statistics grid:
   team extremes derived client-side from the real standings
   table (/api/stats/standings), and team rankings computed by
   the server from stored final results (/api/stats/rankings).
   The Elo panel itself stays in the predictions section —
   nothing is duplicated here. */
Object.assign(dict.en,{statsExtremes:'Team extremes',statsAttack:'Strongest attack',statsDefence:'Strongest defence',statsMostWins:'Most wins',statsDerived:'Derived from the stored league table',statsRankings:'Team rankings',statsRankingsNote:'Computed from stored final results only',statsRankingsCount:'matches counted',statsNoTable:'No final match results stored.',statsClub:'Club'});
Object.assign(dict.ar,{statsExtremes:'أرقام الفرق القصوى',statsAttack:'أقوى هجوم',statsDefence:'أقوى دفاع',statsMostWins:'الأكثر فوزاً',statsDerived:'مشتقة من جدول الترتيب المحفوظ',statsRankings:'تصنيف الفرق',statsRankingsNote:'محسوب من النتائج النهائية المحفوظة فقط',statsRankingsCount:'مباراة محتسبة',statsNoTable:'لا توجد نتائج نهائية محفوظة.',statsClub:'النادي'});
const statsExtrasData={table:null,rankings:null,err:false};
const statsPanelEls={ex:null,rk:null};
function statsExtremes(rows){
 const list=(rows||[]).filter(x=>x&&Number(x.played)>0);
 const top=cmp=>list.slice().sort(cmp).slice(0,3);
 return {
  attack:top((a,b)=>(b.gf-a.gf)||(b.points-a.points)),
  defence:top((a,b)=>(a.ga-b.ga)||(b.points-a.points)),
  wins:top((a,b)=>(b.won-a.won)||(b.points-a.points))
 };
}
function statsExtremeGroup(title,rows,key,unit){
 if(!rows.length)return '';
 return `<h4 class="lg-subhead">${esc(title)}</h4>${rows.map(x=>`<div class="scorer-row"><span>${esc(teamName(x.team))}</span><b>${esc(x[key])} <small>${esc(unit)}</small></b></div>`).join('')}`;
}
function statsExtremesHtml(){
 if(statsExtrasData.err)return errorStateHtml('','statsExtras');
 const d=statsExtrasData.table;
 if(!d)return linesSkeletonHtml(2);
 const rows=d.items||[];
 if(!rows.length)return `<p>${esc(t('statsNoTable'))}</p>`;
 const ex=statsExtremes(rows);
 const league=d.league_filter?leagueName({league:d.league_filter}):'';
 return `<small>${esc(t('statsDerived'))}${league?' · '+esc(league):''}</small>${freshnessHtml(d)}`
  +statsExtremeGroup(t('statsAttack'),ex.attack,'gf','GF')
  +statsExtremeGroup(t('statsDefence'),ex.defence,'ga','GA')
  +statsExtremeGroup(t('statsMostWins'),ex.wins,'won','W');
}
function statsRankingsHtml(){
 if(statsExtrasData.err)return errorStateHtml('','statsExtras');
 const d=statsExtrasData.rankings;
 if(!d)return linesSkeletonHtml(2);
 const rows=(d.items||[]).slice(0,10);
 if(!rows.length)return `<p>${esc(t('statsNoTable'))}</p>`;
 return `<small>${esc(t('statsRankingsNote'))} · ${esc(d.matches_counted??'')} ${esc(t('statsRankingsCount'))}</small><div class="table-scroll"><table class="standings-table"><thead><tr><th>#</th><th>${esc(t('statsClub'))}</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GF</th><th>GA</th><th>Pts</th></tr></thead><tbody>${rows.map(x=>`<tr><td>${esc(x.rank)}</td><td>${esc(teamName(x.team))}</td><td>${esc(x.played)}</td><td>${esc(x.won)}</td><td>${esc(x.drawn)}</td><td>${esc(x.lost)}</td><td>${esc(x.goals_for)}</td><td>${esc(x.goals_against)}</td><td><b>${esc(x.points)}</b></td></tr>`).join('')}</tbody></table></div>`;
}
function statsPanels(){
 const grid=document.querySelector('#directory .stats-grid');if(!grid)return false;
 if(!statsPanelEls.ex){
  const p=document.createElement('article');p.className='stats-panel';
  p.innerHTML=`<h3></h3><div id="extremes-results"></div>`;grid.appendChild(p);
  statsPanelEls.ex=p;
 }
 if(!statsPanelEls.rk){
  const p=document.createElement('article');p.className='stats-panel';
  p.innerHTML=`<h3></h3><div id="rankings-results"></div>`;grid.appendChild(p);
  statsPanelEls.rk=p;
 }
 statsPanelEls.ex.querySelector('h3').textContent=t('statsExtremes');
 statsPanelEls.rk.querySelector('h3').textContent=t('statsRankings');
 statsPanelEls.ex.querySelector('#extremes-results').innerHTML=statsExtremesHtml();
 statsPanelEls.rk.querySelector('#rankings-results').innerHTML=statsRankingsHtml();
 return true;
}
async function loadStatsExtrasData(){
 try{
  const [tr,rr]=await Promise.all([fetch('/api/stats/standings'),fetch('/api/stats/rankings?type=team&metric=points')]);
  const [td,rd]=await Promise.all([tr.json(),rr.json()]);
  if(!tr.ok)throw Error(td.error||'Statistics unavailable');
  if(!rr.ok)throw Error(rd.error||'Rankings unavailable');
  statsExtrasData.table=td;statsExtrasData.rankings=rd;statsExtrasData.err=false;
 }catch(e){statsExtrasData.err=true;}
 statsPanels();
}
let statsExtrasMounted=false;
function mountStatsExtras(){
 if(!statsPanels())return;
 if(statsExtrasMounted&&!statsExtrasData.err)return;
 statsExtrasMounted=true;loadStatsExtrasData();
}
retryActions.statsExtras=()=>{statsExtrasData.err=false;statsExtrasMounted=false;mountStatsExtras();};
window.KoooraStats={mount:mountStatsExtras,refresh:()=>{if(statsExtrasMounted)statsPanels();}};
