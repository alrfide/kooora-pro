// KOOORA PRO admin bundle — standalone, never shipped with the public web app.
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const load = () => {}; // the public feed belongs to the web app, not this console
const loadBroadcastGuide = () => {}; // broadcast guide is read-only here

let adminToken=sessionStorage.getItem('kooora-admin-token')||'';const login=document.querySelector('#login-form'),workspace=document.querySelector('#admin-workspace'),loginBox=document.querySelector('#admin-login');
async function adminFetch(path,opts={}){return fetch(path,{...opts,headers:{'Content-Type':'application/json','Authorization':'Bearer '+adminToken,...opts.headers}});}
async function loadCommunityReports(){
 const root=document.querySelector('#community-report-list');if(!root)return;root.textContent='Loading reports…';
 try{const r=await adminFetch('/api/admin/community/reports?status=pending');const d=await r.json();if(!r.ok)throw Error(d.error||'Could not load reports');root.innerHTML=d.items.length?d.items.map(x=>`<article class="community-card"><strong>${esc(x.target_type)} · ${esc(x.reason)}</strong><p>${esc(x.details||'No extra details')}</p><small>Reported by @${esc(x.reporter)} · ${new Date(x.created_at*1000).toLocaleString()}</small><div class="community-actions"><button type="button" data-mod-action="hide" data-mod-type="${esc(x.target_type)}" data-mod-id="${esc(x.target_id)}">Hide content</button><button type="button" data-mod-action="dismiss_report" data-mod-type="report" data-mod-id="${esc(x.id)}">Dismiss</button>${x.target_type==='user'?`<button type="button" data-mod-action="suspend_user" data-mod-type="user" data-mod-id="${esc(x.target_id)}">Suspend user</button>`:''}</div></article>`).join(''):'<p>No pending reports.</p>';}catch(e){root.textContent=e.message;}
}
// Phase 10 newsroom: editorial workflow over generated match reports.
let currentReportId='';
async function loadReports(){
 const root=document.querySelector('#report-list');if(!root)return;root.textContent='Loading reports…';
 try{const status=document.querySelector('#report-status').value;const r=await adminFetch('/api/admin/reports?status='+encodeURIComponent(status));const d=await r.json();if(!r.ok)throw Error(d.error||'Could not load reports');root.innerHTML=d.items.length?d.items.map(x=>`<article class="community-card"><strong>${esc(x.headline)}</strong><p><small>${esc(x.league||'')} · ${esc(x.match_id)} · الحالة: ${esc(x.status)} · التحقق الرقمي: ${x.verification_ok?'✅ ناجح':'❌ فاشل'+(x.verification_failures&&x.verification_failures.length?' ('+x.verification_failures.join(', ')+')':'')}</small></p><div class="community-actions"><button type="button" data-report-open="${esc(x.id)}">فتح في المحرر</button>${x.status==='published'?`<a href="/report/${esc(x.id)}" target="_blank" rel="noopener">عرض الصفحة المنشورة</a>`:''}</div></article>`).join(''):'<p>No reports in this state yet. Generate drafts for a date above.</p>';}catch(e){root.textContent=e.message;}
}
async function openReport(id){
 currentReportId=id;const editor=document.querySelector('#report-editor');editor.hidden=false;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(id));const d=await r.json();if(!r.ok)throw Error(d.error||'Could not load report');const item=d.item;document.querySelector('#report-editor-title').textContent='Report · '+item.match_id+' · '+item.status;document.querySelector('#report-headline').value=item.headline;document.querySelector('#report-body').value=item.body;document.querySelector('#report-facts').textContent=JSON.stringify(item.facts,null,1);const v=item.verification||{};document.querySelector('#report-verification').textContent=v.ok?`✅ التحقق الرقمي ناجح — ${v.checked} رقماً كلها من بيانات المصدر المخزّنة.`:`❌ التحقق الرقمي فاشل — أرقام لا أثر لها في المصدر: ${(v.failures||[]).join(', ')||'غير معروفة'}. لا يمكن النشر قبل الإصلاح.`;}catch(e){document.querySelector('#report-verification').textContent=e.message;}
}
document.querySelector('#report-refresh')?.addEventListener('click',loadReports);
document.querySelector('#report-list')?.addEventListener('click',event=>{const b=event.target.closest('[data-report-open]');if(b)openReport(b.dataset.reportOpen);});
document.querySelector('#report-generate')?.addEventListener('click',async()=>{
 const date=document.querySelector('#report-date').value;const state=document.querySelector('#admin-state');
 if(!date){state.textContent='Choose a date to generate drafts.';return;}
 try{const r=await adminFetch('/api/admin/reports/generate',{method:'POST',body:JSON.stringify({date})});const d=await r.json();if(!r.ok)throw Error(d.error||'Generation failed');state.textContent=`Generation for ${date}: ${d.created} created, ${d.existing} existing, ${d.skipped} skipped.`;document.querySelector('#report-status').value='draft';await loadReports();}catch(e){state.textContent=e.message;}
});
document.querySelector('#report-save')?.addEventListener('click',async()=>{
 if(!currentReportId)return;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(currentReportId)+'/edit',{method:'POST',body:JSON.stringify({headline:document.querySelector('#report-headline').value,body:document.querySelector('#report-body').value})});const d=await r.json();if(!r.ok)throw Error(d.error||'Save failed');await openReport(currentReportId);await loadReports();}catch(e){document.querySelector('#report-verification').textContent=e.message;}
});
document.querySelector('#report-publish')?.addEventListener('click',async()=>{
 if(!currentReportId)return;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(currentReportId)+'/publish',{method:'POST',body:'{}'});const d=await r.json();if(!r.ok)throw Error(d.detail||d.error||'Publish failed');await openReport(currentReportId);await loadReports();}catch(e){document.querySelector('#report-verification').textContent=e.message;}
});
document.querySelector('#report-archive')?.addEventListener('click',async()=>{
 if(!currentReportId)return;
 try{const r=await adminFetch('/api/admin/reports/'+encodeURIComponent(currentReportId)+'/archive',{method:'POST',body:'{}'});const d=await r.json();if(!r.ok)throw Error(d.error||'Archive failed');await openReport(currentReportId);await loadReports();}catch(e){document.querySelector('#report-verification').textContent=e.message;}
});
document.querySelector('#community-reports-refresh')?.addEventListener('click',loadCommunityReports);
document.querySelector('#community-report-list')?.addEventListener('click',async event=>{
 const button=event.target.closest('[data-mod-action]');if(!button)return;
 try{const r=await adminFetch('/api/admin/community/moderate',{method:'POST',body:JSON.stringify({action:button.dataset.modAction,target_type:button.dataset.modType,target_id:button.dataset.modId,reason:'Reviewed from moderation queue'})});const d=await r.json();if(!r.ok)throw Error(d.error||'Moderation action failed');await loadCommunityReports();}catch(e){document.querySelector('#admin-state').textContent=e.message;}
});
async function showAdmin(){if(!adminToken)return;const [r,meResponse]=await Promise.all([adminFetch('/api/admin/summary'),adminFetch('/api/admin/me')]);if(!r.ok||!meResponse.ok){adminToken='';sessionStorage.removeItem('kooora-admin-token');return;}const [s,me]=await Promise.all([r.json(),meResponse.json()]);loginBox.hidden=true;workspace.hidden=false;document.querySelector('#admin-identity').textContent=`Signed in: ${me.username} · Role: ${me.role}`;document.querySelector('#match-form').hidden=!['admin','editor'].includes(me.role);const bf=document.querySelector('#broadcast-form'),bof=document.querySelector('#broadcast-override-form');if(bf)bf.hidden=!['admin','editor'].includes(me.role);if(bof)bof.hidden=!['admin','editor'].includes(me.role);document.querySelector('.identity-review').hidden=!['admin','reviewer'].includes(me.role);document.querySelector('.community-moderation').hidden=!['admin','reviewer'].includes(me.role);if(['admin','reviewer'].includes(me.role))await loadCommunityReports();const edPanel=document.querySelector('.editorial-panel');if(edPanel){edPanel.hidden=!['admin','editor'].includes(me.role);if(!edPanel.hidden)await loadReports();}document.querySelector('#admin-stats').innerHTML=Object.entries(s).map(([k,v])=>`<span>${esc(k)}: ${v}</span>`).join('');await loadIntegrationOps();await loadPlatformHealth();}
login.addEventListener('submit',async e=>{e.preventDefault();const state=document.querySelector('#admin-state');try{const r=await fetch('/api/admin/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:document.querySelector('#admin-user').value,password:document.querySelector('#admin-pass').value})});const d=await r.json();if(!r.ok)throw Error(d.error||'Login failed');adminToken=d.token;sessionStorage.setItem('kooora-admin-token',adminToken);await showAdmin();}catch(err){state.textContent=err.message;}});
document.querySelector('#match-form').addEventListener('submit',async e=>{e.preventDefault();const f=new FormData(e.currentTarget),m=Object.fromEntries(f.entries());m.kickoff=new Date(m.kickoff).toISOString();m.home_score=null;m.away_score=null;try{const r=await adminFetch('/api/admin/matches',{method:'POST',body:JSON.stringify(m)});const d=await r.json();if(!r.ok)throw Error(d.error);document.querySelector('#admin-state').textContent='Match saved as DEMO data.';e.currentTarget.reset();load();}catch(err){document.querySelector('#admin-state').textContent=err.message;}});

const reviewList=document.querySelector('#identity-review-list');
async function loadIdentityReview(){if(!reviewList)return;reviewList.textContent='Loading pending identities…';try{const source=document.querySelector('#review-source').value,type=document.querySelector('#review-type').value;const [pending,entities]=await Promise.all([adminFetch(`/api/admin/integration/identity-review?source=${encodeURIComponent(source)}&entity_type=${encodeURIComponent(type)}`),adminFetch(`/api/admin/integration/entities?entity_type=${encodeURIComponent(type)}`)]);const pd=await pending.json(),ed=await entities.json();if(!pending.ok||!entities.ok)throw Error(pd.error||ed.error||'Unable to load identity review');if(!pd.items.length){reviewList.textContent='No pending records for this source and type.';return;}reviewList.innerHTML=pd.items.map((item,index)=>`<article class="review-item" data-index="${index}"><strong>${esc(item.payload?.name||item.source_entity_name||item.external_id)}</strong><small>${esc(item.source)} · ${esc(item.entity_type)} · External ID: ${esc(item.external_id)}</small><div class="review-actions"><button type="button" data-suggest="${index}">Find suggestions</button><select data-candidate="${index}" aria-label="Canonical identity"><option value="">Choose canonical entity</option>${ed.items.map(e=>`<option value="${esc(e.id)}">${esc(e.display_name)} · ${esc(e.id)}</option>`).join('')}</select><button type="button" data-link="${index}">Confirm link</button></div><div class="review-status" data-status="${index}"></div></article>`).join('');reviewList._pending=pd.items;}catch(error){reviewList.textContent=error.message;}}
document.querySelector('#review-load')?.addEventListener('click',loadIdentityReview);
reviewList?.addEventListener('click',async event=>{const suggest=event.target.closest('[data-suggest]'),link=event.target.closest('[data-link]');if(!suggest&&!link)return;const index=Number((suggest||link).dataset[suggest?'suggest':'link']),item=reviewList._pending?.[index];if(!item)return;const status=reviewList.querySelector(`[data-status="${index}"]`);try{if(suggest){const query=new URLSearchParams({source:item.source,entity_type:item.entity_type,external_id:item.external_id});const response=await adminFetch('/api/admin/integration/identity-suggestions?'+query);const data=await response.json();if(!response.ok)throw Error(data.error||'Suggestion request failed');const select=reviewList.querySelector(`[data-candidate="${index}"]`);for(const option of data.items){if(![...select.options].some(x=>x.value===option.canonical_entity_id)){const el=document.createElement('option');el.value=option.canonical_entity_id;el.textContent=`${option.display_name} · ${Math.round(option.score*100)}%`;select.append(el);}}status.textContent=data.items.length?`${data.items.length} suggestions loaded. Review carefully before confirming.`:'No close suggestions found; choose an entity manually if appropriate.';}else{const select=reviewList.querySelector(`[data-candidate="${index}"]`);if(!select.value)throw Error('Choose a canonical entity first.');const response=await adminFetch('/api/admin/integration/identity-review/link',{method:'POST',body:JSON.stringify({source:item.source,entity_type:item.entity_type,external_id:item.external_id,canonical_entity_id:select.value,confidence:1})});const data=await response.json();if(!response.ok)throw Error(data.error||'Link failed');status.textContent='Identity linked successfully.';setTimeout(loadIdentityReview,500);}}catch(error){status.textContent=error.message;}});
document.querySelector('#broadcast-form')?.addEventListener('submit',async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget).entries());try{const r=await adminFetch('/api/admin/broadcast/entry',{method:'POST',body:JSON.stringify(f)});const d=await r.json();if(!r.ok)throw Error(d.error);document.querySelector('#admin-state').textContent='Broadcast guide entry saved.';e.currentTarget.reset();loadBroadcastGuide();}catch(err){document.querySelector('#admin-state').textContent=err.message;}});
document.querySelector('#broadcast-override-form')?.addEventListener('submit',async e=>{e.preventDefault();const f=Object.fromEntries(new FormData(e.currentTarget).entries());try{const r=await adminFetch('/api/admin/broadcast/override',{method:'POST',body:JSON.stringify(f)});const d=await r.json();if(!r.ok)throw Error(d.error);document.querySelector('#admin-state').textContent='Broadcast match override saved.';e.currentTarget.reset();}catch(err){document.querySelector('#admin-state').textContent=err.message;}});
document.querySelector('#admin-logout').addEventListener('click',async()=>{await adminFetch('/api/admin/logout',{method:'POST',body:'{}'});adminToken='';sessionStorage.removeItem('kooora-admin-token');workspace.hidden=true;loginBox.hidden=false;});showAdmin();


// Authenticated operations dashboard: reports stored state only; it never implies live upstream reachability.
async function loadIntegrationOps(){
 const counts=document.querySelector('#integration-counts'),runs=document.querySelector('#sync-run-list');
 if(!counts||!runs)return;
 counts.textContent='Loading canonical integration metrics…';runs.textContent='Loading sync history…';
 try{
  const [summaryResponse,runsResponse]=await Promise.all([adminFetch('/api/admin/integration/summary'),adminFetch('/api/admin/integration/sync-runs')]);
  const [summary,runData]=await Promise.all([summaryResponse.json(),runsResponse.json()]);
  if(!summaryResponse.ok||!runsResponse.ok)throw Error(summary.error||runData.error||'Unable to load integration metrics');
  counts.innerHTML=Object.entries(summary.counts||{}).map(([key,value])=>`<span>${esc(key.replaceAll('_',' '))}: ${esc(value)}</span>`).join('')||'No canonical records yet.';
  const items=runData.items||[];
  runs.innerHTML=items.length?items.map(run=>`<article class="sync-run"><div><strong>${esc(run.source)} · ${esc(run.status)}</strong><small>Started: ${esc(new Date(run.started_at*1000).toLocaleString())}</small></div><div class="sync-metrics"><span>Fetched ${esc(run.fetched_count)}</span><span>Inserted ${esc(run.inserted_count)}</span><span>Updated ${esc(run.updated_count)}</span><span>Errors ${esc(run.error_count)}</span></div></article>`).join(''):'No synchronization runs have been recorded.';
 }catch(error){counts.textContent=error.message;runs.textContent='Sync history unavailable.';}
}
document.querySelector('#ops-refresh')?.addEventListener('click',loadIntegrationOps);

async function loadPlatformHealth(){
 const root=document.querySelector('#platform-health');if(!root)return;
 root.textContent='Checking runtime health…';
 try{
  const response=await adminFetch('/api/admin/monitoring');
  const data=await response.json();
  if(!response.ok)throw Error(data.error||'Health check failed');
  const rows=[
   ['Application database','SQLite (single-instance mode)'],
   ['Cache backend',data.cache?.backend||'unknown'],
   ['Admin sessions',data.sessions?.admin_backend||'unknown'],
   ['Fan sessions',data.sessions?.user_backend||'unknown'],
   ['PostgreSQL probe',data.postgres?.connected?'connected':'not connected'],
   ['Data provider',data.provider?.configured?'API key configured':'demo / no provider key'],
   ['HTTP requests',String(data.http?.http_requests ?? 0)],
   ['HTTP 5xx errors',String(data.http?.http_5xx ?? 0)],
   ...Object.entries(data.database?.counts||{}).map(([table,count])=>[`Records · ${table}`,String(count)])
  ];
  root.innerHTML=rows.map(([label,value])=>`<span><strong>${esc(label)}:</strong> ${esc(value)}</span>`).join('')+
   `<span><strong>Snapshot updated:</strong> ${esc(new Date().toLocaleTimeString())}</span>`;
 }catch(error){root.textContent=error.message;}
}
document.querySelector('#platform-health-refresh')?.addEventListener('click',loadPlatformHealth);

document.querySelector('#match-inspector-form')?.addEventListener('submit',async event=>{
 event.preventDefault();const target=document.querySelector('#match-inspector-result');target.textContent='Loading stored match details…';
 try{const fixtureId=document.querySelector('#inspect-fixture-id').value.trim();const response=await adminFetch('/api/admin/integration/match-details?fixture_id='+encodeURIComponent(fixtureId));const data=await response.json();if(!response.ok)throw Error(data.error||'Inspection failed');
  target.innerHTML=data.items.length?data.items.map(item=>`<article class="review-item"><strong>${esc(item.entity_type)} · ${esc(item.external_id)}</strong><small>${esc(item.source)} · ${esc(new Date(item.last_seen_at*1000).toLocaleString())}</small><pre>${esc(JSON.stringify(item.payload,null,2))}</pre></article>`).join(''):'No stored event, lineup or statistics records were found for this fixture ID.';
 }catch(error){target.textContent=error.message;}
});
