/* KOOORA PRO — Stage 7 fan account view. Lazily loaded by
   loadFanWorkspace() in app.js (never part of the initial payload;
   see packages/config/performance-budget.json). Reorganises the
   existing #fan section into a tabbed account page WITHOUT replacing
   the shell: the static forms and controls keep their app.js
   listeners (auth submit, follow forms, unfollow delegation, prefs
   save, mark-all-read, the push enable flow) and are only MOVED into
   tab panels. Session handling is unchanged — fanToken/fanFetch in
   app.js remain the single source of truth. The favorites API only
   accepts teams and competitions (verified: player/match return
   400), and /api/account/me carries id/username/email only, so the
   profile shows exactly those — no invented member-since date. */
Object.assign(dict.en,{acctSignIn:'Sign in',acctRegister:'Create account',acctUnlockTitle:'With a free account you can:',acctUnlockFavs:'Follow teams and competitions and build your favorites list',acctUnlockAlerts:'Receive goal and match-event alerts in the app and in your browser',acctUnlockFeed:'See a match feed personalised to the teams and competitions you follow',acctTabProfile:'Profile',acctTabFavorites:'Favorites',acctTabNotifications:'Notifications',acctTabSettings:'Alerts & settings',acctSignedInAs:'Signed in as',acctUsername:'Username',acctEmail:'Email',acctFeedNote:'A feed built from the teams and competitions you follow.',acctFeedNoteEmpty:'Follow teams to personalize this feed.',acctNoFixtures:'No matching fixtures in the currently stored catalogue.',acctChooseTeam:'Choose a team',acctChooseLeague:'Choose a competition',acctNoFavorites:'No followed teams or competitions yet — pick one from the lists above to follow it here.',acctUnfollow:'Unfollow',acctTypeTeam:'Team',acctTypeLeague:'Competition',acctNoNotifications:'No notifications yet.',acctMarkRead:'Mark read',acctPushTitle:'Browser & push alerts',acctPushChecking:'Checking alert status…',acctPushOn:'Alerts are ON for this browser and your subscription is saved on the server.',acctPushNoDelivery:'Note: server push-delivery keys are not configured yet, so for now alerts also arrive while the site is open.',acctPushOff:'Alerts are off for this browser.',acctPushBrowserOnly:'This browser has a subscription that is not saved to your account — use “Enable browser alerts” to save it.',acctPushUnsupported:'This browser does not support web push. In-app notifications still appear in the Notifications tab.',acctPushDenied:'Notification permission is blocked in this browser — allow notifications in the browser settings to receive alerts.',acctPushDisable:'Disable alerts',acctPushDisabled:'Alerts disabled for this browser.',acctPushSaved:'Saved alert subscriptions on your account:',acctPrefsTitle:'Notification preferences',acctLanguage:'Language',acctTheme:'Appearance',acctThemeSystem:'System',acctThemeDark:'Dark',acctThemeLight:'Light'});
Object.assign(dict.ar,{acctSignIn:'تسجيل الدخول',acctRegister:'إنشاء حساب',acctUnlockTitle:'بحساب مجاني يمكنك:',acctUnlockFavs:'متابعة الفرق والبطولات وبناء قائمة مفضلتك',acctUnlockAlerts:'تلقي تنبيهات الأهداف وأحداث المباريات في التطبيق وفي متصفحك',acctUnlockFeed:'مشاهدة موجز مباريات مخصص للفرق والبطولات التي تتابعها',acctTabProfile:'الملف الشخصي',acctTabFavorites:'المفضلة',acctTabNotifications:'الإشعارات',acctTabSettings:'التنبيهات والإعدادات',acctSignedInAs:'تم تسجيل الدخول باسم',acctUsername:'اسم المستخدم',acctEmail:'البريد الإلكتروني',acctFeedNote:'موجز مبني على الفرق والبطولات التي تتابعها.',acctFeedNoteEmpty:'تابع الفرق لتخصيص هذا الموجز.',acctNoFixtures:'لا توجد مباريات مطابقة في الكتالوج المخزن حالياً.',acctChooseTeam:'اختر فريقاً',acctChooseLeague:'اختر بطولة',acctNoFavorites:'لا توجد فرق أو بطولات متابعة بعد — اختر من القوائم أعلاه لمتابعتها هنا.',acctUnfollow:'إلغاء المتابعة',acctTypeTeam:'فريق',acctTypeLeague:'بطولة',acctNoNotifications:'لا توجد إشعارات بعد.',acctMarkRead:'تحديد كمقروء',acctPushTitle:'تنبيهات المتصفح والدفع',acctPushChecking:'جارٍ التحقق من حالة التنبيهات…',acctPushOn:'التنبيهات مفعلة لهذا المتصفح واشتراكك محفوظ على الخادم.',acctPushNoDelivery:'ملاحظة: مفاتيح توصيل الدفع غير مهيأة على الخادم بعد، لذا تصل التنبيهات حالياً أيضاً أثناء فتح الموقع.',acctPushOff:'التنبيهات متوقفة لهذا المتصفح.',acctPushBrowserOnly:'هذا المتصفح لديه اشتراك غير محفوظ في حسابك — استخدم «تفعيل تنبيهات المتصفح» لحفظه.',acctPushUnsupported:'هذا المتصفح لا يدعم تنبيهات الدفع. ما زالت إشعارات التطبيق تظهر في تبويب الإشعارات.',acctPushDenied:'إذن الإشعارات محظور في هذا المتصفح — اسمح بالإشعارات من إعدادات المتصفح لتلقي التنبيهات.',acctPushDisable:'إيقاف التنبيهات',acctPushDisabled:'تم إيقاف التنبيهات لهذا المتصفح.',acctPushSaved:'اشتراكات التنبيهات المحفوظة في حسابك:',acctPrefsTitle:'تفضيلات الإشعارات',acctLanguage:'اللغة',acctTheme:'المظهر',acctThemeSystem:'النظام',acctThemeDark:'داكن',acctThemeLight:'فاتح'});
const fanData={token:'',me:null,catalogTeams:null,catalogLeagues:null,favorites:null,notifications:null,unread:0,prefs:null,personal:null,push:null,tab:'profile',authMode:'login',loaded:false};
let acctBuilt=false,acctAuthBuilt=false;
function acctQs(s){return document.querySelector(s);}
/* ---------- logged-out card: mode switch + honest unlock list ---------- */
function buildAuth(){
 if(acctAuthBuilt)return;acctAuthBuilt=true;
 const auth=acctQs('#fan-auth');if(!auth)return;
 const sw=document.createElement('div');sw.className='tabs acct-mode';sw.setAttribute('role','tablist');
 sw.innerHTML=`<button type="button" class="tab" data-acct-mode="login">${esc(t('acctSignIn'))}</button><button type="button" class="tab" data-acct-mode="register">${esc(t('acctRegister'))}</button>`;
 auth.insertBefore(sw,auth.firstChild);
 const unlock=document.createElement('div');
 unlock.innerHTML=`<p class="fan-note acct-unlock-title">${esc(t('acctUnlockTitle'))}</p><ul class="acct-unlock"><li>${esc(t('acctUnlockFavs'))}</li><li>${esc(t('acctUnlockAlerts'))}</li><li>${esc(t('acctUnlockFeed'))}</li></ul>`;
 auth.appendChild(unlock);
 applyAuthMode();
}
function applyAuthMode(){
 const login=acctQs('#fan-login'),reg=acctQs('#fan-register');if(!login||!reg)return;
 login.hidden=fanData.authMode!=='login';reg.hidden=fanData.authMode!=='register';
 document.querySelectorAll('[data-acct-mode]').forEach(b=>{const on=b.dataset.acctMode===fanData.authMode;b.classList.toggle('is-active',on);b.setAttribute('aria-selected',on?'true':'false');});
}
function renderAuthText(){
 const sw=acctQs('.acct-mode');
 if(sw&&sw.children.length>1){sw.children[0].textContent=t('acctSignIn');sw.children[1].textContent=t('acctRegister');}
 const title=acctQs('.acct-unlock-title');if(title)title.textContent=t('acctUnlockTitle');
 const ul=acctQs('.acct-unlock');
 if(ul&&ul.children.length>2){ul.children[0].textContent=t('acctUnlockFavs');ul.children[1].textContent=t('acctUnlockAlerts');ul.children[2].textContent=t('acctUnlockFeed');}
 applyAuthMode();
}
function showAuth(){
 const auth=acctQs('#fan-auth'),ws=acctQs('#fan-workspace');
 if(ws)ws.hidden=true;if(auth)auth.hidden=false;
 const st=acctQs('#fan-state');if(st&&auth)auth.appendChild(st);
 buildAuth();renderAuthText();
}
/* ---------- workspace: build tab panels by MOVING the static blocks ---------- */
function buildWorkspace(){
 if(acctBuilt)return;acctBuilt=true;
 const ws=acctQs('#fan-workspace');if(!ws)return;
 const bar=document.createElement('div');bar.className='tabs acct-tabs';bar.setAttribute('role','tablist');bar.id='acct-tabs';
 ws.insertBefore(bar,ws.firstChild);
 const panels={};
 for(const name of ['profile','favorites','notifications','settings']){
  const panel=document.createElement('div');panel.className='acct-panel';panel.dataset.acctPanel=name;panel.hidden=true;ws.appendChild(panel);panels[name]=panel;
 }
 const identity=acctQs('#fan-identity');if(identity)panels.profile.appendChild(identity);
 const details=document.createElement('div');details.id='acct-profile-details';panels.profile.appendChild(details);
 const personal=ws.querySelector('.personalized-home');if(personal)panels.profile.appendChild(personal);
 const logout=acctQs('#fan-logout');if(logout)panels.profile.appendChild(logout);
 const cols=ws.querySelector('.fan-columns');
 const colFav=cols?cols.children[0]:null;
 if(colFav){colFav.classList.add('acct-card');panels.favorites.appendChild(colFav);}
 const colNot=colFav&&cols?cols.children[0]:null;
 let prefs=null;
 if(colNot){
  const wrap=document.createElement('div');wrap.className='acct-card';panels.notifications.appendChild(wrap);
  const head=colNot.querySelector('h3');if(head)wrap.appendChild(head);
  prefs=colNot.querySelector('.fan-preferences');
  const readAll=colNot.querySelector('#read-all-notifications');if(readAll)wrap.appendChild(readAll);
  const list=colNot.querySelector('#fan-notifications');if(list)wrap.appendChild(list);
  if(!colNot.children.length)colNot.remove();
 }
 const pushHead=document.createElement('h3');pushHead.dataset.acctText='acctPushTitle';pushHead.textContent=t('acctPushTitle');panels.settings.appendChild(pushHead);
 const pushState=document.createElement('p');pushState.className='fan-note';pushState.id='acct-push-state';panels.settings.appendChild(pushState);
 const pushRow=document.createElement('div');pushRow.className='acct-push-row';panels.settings.appendChild(pushRow);
 const enable=acctQs('#enable-browser-notifications');if(enable)pushRow.appendChild(enable);
 const disable=document.createElement('button');disable.type='button';disable.id='acct-push-disable';disable.textContent=t('acctPushDisable');pushRow.appendChild(disable);
 const saved=document.createElement('p');saved.className='fan-note';saved.id='acct-push-saved';panels.settings.appendChild(saved);
 const prefsHead=document.createElement('h3');prefsHead.dataset.acctText='acctPrefsTitle';prefsHead.textContent=t('acctPrefsTitle');panels.settings.appendChild(prefsHead);
 if(prefs)panels.settings.appendChild(prefs);
 const langRow=document.createElement('div');langRow.className='acct-setting-row';
 langRow.innerHTML=`<span data-acct-text="acctLanguage">${esc(t('acctLanguage'))}</span><span class="tabs"><button type="button" class="tab" data-acct-lang="ar">العربية</button><button type="button" class="tab" data-acct-lang="en">English</button></span>`;
 panels.settings.appendChild(langRow);
 const themeRow=document.createElement('div');themeRow.className='acct-setting-row';
 themeRow.innerHTML=`<span data-acct-text="acctTheme">${esc(t('acctTheme'))}</span><select id="acct-theme" aria-label="${esc(t('acctTheme'))}"><option value="system">${esc(t('acctThemeSystem'))}</option><option value="dark">${esc(t('acctThemeDark'))}</option><option value="light">${esc(t('acctThemeLight'))}</option></select>`;
 panels.settings.appendChild(themeRow);
 themeRow.querySelector('#acct-theme').value=localStorage.getItem('kooora-theme')||'system';
 const toolbar=ws.querySelector('.fan-toolbar');if(toolbar&&!toolbar.children.length)toolbar.remove();
 if(cols&&!cols.children.length)cols.remove();
 const state=acctQs('#fan-state');if(state)ws.insertBefore(state,bar.nextSibling);
 renderAcctTabs();
}
/* ---------- chrome: tab bar, static labels, language buttons ---------- */
function renderAcctTabs(){
 const bar=acctQs('#acct-tabs');if(!bar)return;
 const tabs=[['profile','acctTabProfile'],['favorites','acctTabFavorites'],['notifications','acctTabNotifications'],['settings','acctTabSettings']];
 bar.innerHTML=tabs.map(([id,key])=>`<button type="button" class="tab${fanData.tab===id?' is-active':''}" data-acct-tab="${id}" role="tab" aria-selected="${fanData.tab===id?'true':'false'}">${esc(t(key))}${id==='notifications'&&fanData.unread?` <span class="acct-badge">${esc(fanData.unread)}</span>`:''}</button>`).join('');
 document.querySelectorAll('[data-acct-panel]').forEach(p=>{p.hidden=p.dataset.acctPanel!==fanData.tab;});
 document.querySelectorAll('[data-acct-text]').forEach(el=>{el.textContent=t(el.dataset.acctText);});
 document.querySelectorAll('[data-acct-lang]').forEach(b=>b.classList.toggle('is-active',b.dataset.acctLang===currentLang));
 const disable=acctQs('#acct-push-disable');if(disable)disable.textContent=t('acctPushDisable');
 const ts=acctQs('#acct-theme');
 if(ts){const v=ts.value;ts.innerHTML=`<option value="system">${esc(t('acctThemeSystem'))}</option><option value="dark">${esc(t('acctThemeDark'))}</option><option value="light">${esc(t('acctThemeLight'))}</option>`;ts.value=v;}
}
/* ---------- per-tab renderers (cached fanData; mount() refetches) ---------- */
function renderProfile(){
 if(!fanData.me)return;
 const idEl=acctQs('#fan-identity');if(idEl)idEl.textContent=`${t('acctSignedInAs')} ${fanData.me.username}`;
 const d=acctQs('#acct-profile-details');
 if(d)d.innerHTML=`<p>${esc(t('acctUsername'))}: <strong>${esc(fanData.me.username)}</strong></p><p>${esc(t('acctEmail'))}: ${esc(fanData.me.email||'')}</p>`;
 const personal=fanData.personal,note=acctQs('#personalized-note'),box=acctQs('#personalized-matches');
 if(note&&personal)note.textContent=personal.personalized?t('acctFeedNote'):t('acctFeedNoteEmpty');
 if(box&&personal)box.innerHTML=personal.items&&personal.items.length?personal.items.map(m=>`<article class="fan-item"><strong>${esc(teamName(m.home))} vs ${esc(teamName(m.away))}</strong><span>${esc(leagueName(m))}</span><small>${esc(m.kickoff||'')} · ${esc(label(m.status))}</small></article>`).join(''):`<div class="empty-state"><p>${esc(t('acctNoFixtures'))}</p></div>`;
}
function renderFavorites(){
 const teams=fanData.catalogTeams||[],leagues=fanData.catalogLeagues||[];
 const sel=acctQs('#favorite-team');if(sel)sel.innerHTML=`<option value="">${esc(t('acctChooseTeam'))}</option>`+teams.map(x=>`<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('');
 const lsel=acctQs('#favorite-league');if(lsel)lsel.innerHTML=`<option value="">${esc(t('acctChooseLeague'))}</option>`+leagues.map(x=>`<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('');
 const list=acctQs('#favorite-list');if(!list)return;
 const items=fanData.favorites||[];
 if(!items.length){list.innerHTML=`<div class="empty-state"><p>${esc(t('acctNoFavorites'))}</p></div>`;return;}
 list.innerHTML=items.map(f=>{
  const entity=f.entity_type==='team'?teams.find(x=>x.id===f.entity_id):leagues.find(x=>x.id===f.entity_id);
  const name=entity?entity.name:f.entity_id;
  const link=f.entity_type==='team'
   ?`<span class="team-link" data-team-hub="${esc(f.entity_id)}">${esc(teamName(name))}</span>`
   :`<button type="button" class="lg-open" data-league-open="${esc(name)}">${esc(leagueName({league:name}))}</button>`;
  return `<article class="fan-item"><span>${link} · ${esc(f.entity_type==='team'?t('acctTypeTeam'):t('acctTypeLeague'))}</span><button type="button" data-unfollow="${esc(f.entity_id)}" data-type="${esc(f.entity_type)}">${esc(t('acctUnfollow'))}</button></article>`;
 }).join('');
}
function renderNotifications(){
 const box=acctQs('#fan-notifications');if(!box)return;
 const items=fanData.notifications||[];
 if(!items.length){box.innerHTML=`<div class="empty-state"><p>${esc(t('acctNoNotifications'))}</p></div>`;return;}
 box.innerHTML=items.map(n=>`<article class="fan-item ${n.read_at?'':'unread'}"><strong>${esc(n.title)}</strong><span>${esc(n.body)}</span><small>${esc(new Date(n.created_at*1000).toLocaleString())}</small>${n.read_at?'':`<button type="button" data-acct-read="${esc(n.id)}">${esc(t('acctMarkRead'))}</button>`}</article>`).join('');
}
function renderPrefs(){
 const prefs=(fanData.prefs&&fanData.prefs.preferences)||{};
 document.querySelectorAll('.fan-preferences input[type="checkbox"]').forEach(input=>{
  const labelEl=input.closest('label');
  if(Object.prototype.hasOwnProperty.call(prefs,input.name)){input.checked=!!prefs[input.name];if(labelEl)labelEl.hidden=false;}
  else if(labelEl)labelEl.hidden=true;
 });
}
function renderAcctAll(){renderAcctTabs();renderProfile();renderFavorites();renderNotifications();renderPrefs();}
/* ---------- push alerts: real subscribe state + real unsubscribe ---------- */
async function renderPushState(){
 const box=acctQs('#acct-push-state');if(!box)return;
 box.textContent=t('acctPushChecking');
 try{
  const cfg=await (await fetch('/api/push/config')).json();
  const pushCapable='serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;
  let sub=null;
  if(pushCapable){try{sub=await (await navigator.serviceWorker.ready).pushManager.getSubscription();}catch(_){sub=null;}}
  let serverCount=0;
  try{const r=await fanFetch('/api/push/subscriptions');if(r.ok)serverCount=(await r.json()).count||0;}catch(_){}
  fanData.push={vapid:!!cfg.vapid_configured,subscribed:!!sub,serverCount};
  const enable=acctQs('#enable-browser-notifications'),disable=acctQs('#acct-push-disable'),saved=acctQs('#acct-push-saved');
  if(saved)saved.textContent=`${t('acctPushSaved')} ${serverCount}`;
  if(!pushCapable){box.textContent=t('acctPushUnsupported');if(enable)enable.hidden=true;if(disable)disable.hidden=true;return;}
  if(sub&&serverCount>0){
   box.textContent=t('acctPushOn')+(cfg.vapid_configured?'':' '+t('acctPushNoDelivery'));
   if(enable)enable.hidden=true;if(disable)disable.hidden=false;
  }else if(sub){
   box.textContent=t('acctPushBrowserOnly');
   if(enable)enable.hidden=false;if(disable)disable.hidden=false;
  }else{
   box.textContent=t('acctPushOff')+(Notification.permission==='denied'?' '+t('acctPushDenied'):'');
   if(enable)enable.hidden=false;if(disable)disable.hidden=true;
  }
 }catch(e){box.textContent=e.message;}
}
async function disablePush(){
 try{
  if(!('serviceWorker' in navigator))return;
  const reg=await navigator.serviceWorker.ready;
  const sub=await reg.pushManager.getSubscription();
  if(sub){
   const r=await fanFetch('/api/push/unsubscribe',{method:'POST',body:JSON.stringify({endpoint:sub.endpoint})});
   if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.error||'Could not remove the server subscription');}
   await sub.unsubscribe();
  }
  fanMessage(t('acctPushDisabled'));
 }catch(e){fanMessage(e.message);}
 renderPushState();
}
async function markNotificationRead(id){
 try{
  const r=await fanFetch('/api/notifications/read',{method:'POST',body:JSON.stringify({ids:[id]})});
  if(!r.ok)throw Error('Could not mark the notification as read');
  const item=(fanData.notifications||[]).find(n=>String(n.id)===String(id));
  if(item&&!item.read_at){item.read_at=Math.floor(Date.now()/1000);fanData.unread=Math.max(0,(fanData.unread||1)-1);}
  renderNotifications();renderAcctTabs();
 }catch(e){fanMessage(e.message);}
}
/* ---------- mount / refresh ---------- */
async function mountAccount(){
 if(!fanToken){showAuth();return;}
 buildWorkspace();
 const ws=acctQs('#fan-workspace'),auth=acctQs('#fan-auth');
 if(auth)auth.hidden=true;if(ws)ws.hidden=false;
 if(fanData.token!==fanToken){fanData.token=fanToken;fanData.loaded=false;}
 if(!fanData.loaded)for(const id of ['#favorite-list','#fan-notifications','#personalized-matches']){const el=acctQs(id);if(el)el.innerHTML=linesSkeletonHtml(2);}
 renderAcctTabs();
 try{
  const meResponse=await fanFetch('/api/account/me');
  if(!meResponse.ok){fanToken='';sessionStorage.removeItem('kooora-fan-token');localStorage.removeItem('kooora-fan-token');fanData.token='';fanData.loaded=false;showAuth();return;}
  fanData.me=await meResponse.json();
  const [teamsResponse,leaguesResponse,favoritesResponse,notificationsResponse,prefsResponse,personalResponse]=await Promise.all([fetch('/api/catalog/teams'),fetch('/api/catalog/leagues'),fanFetch('/api/favorites'),fanFetch('/api/notifications'),fanFetch('/api/notification-preferences'),fanFetch('/api/personalized/home')]);
  const [teams,leagues,favorites,notifications,prefs,personal]=await Promise.all([teamsResponse.json(),leaguesResponse.json(),favoritesResponse.json(),notificationsResponse.json(),prefsResponse.json(),personalResponse.json()]);
  fanData.catalogTeams=teams.items||[];fanData.catalogLeagues=leagues.items||[];
  fanData.favorites=favorites.items||[];fanData.notifications=notifications.items||[];
  fanData.unread=typeof notifications.unread_count==='number'?notifications.unread_count:fanData.notifications.filter(n=>!n.read_at).length;
  fanData.prefs=prefs;fanData.personal=personal;fanData.loaded=true;
 }catch(e){
  const errHtml=errorStateHtml(e.message,'account');
  for(const id of ['#favorite-list','#fan-notifications','#personalized-matches']){const el=acctQs(id);if(el)el.innerHTML=errHtml;}
  return;
 }
 renderAcctAll();
 renderPushState();
}
function refreshAccount(){
 if(!fanToken){if(acctAuthBuilt)renderAuthText();return;}
 if(!acctBuilt||!fanData.loaded)return;
 renderAcctAll();
 const ts=acctQs('#acct-theme');if(ts){const v=localStorage.getItem('kooora-theme')||'system';if(ts.value!==v)ts.value=v;}
}
/* ---------- events (delegated on the section; app.js keeps its own) ---------- */
const fanSectionEl=document.querySelector('#fan');
if(fanSectionEl){
 fanSectionEl.addEventListener('click',event=>{
  const mode=event.target.closest('[data-acct-mode]');
  if(mode){fanData.authMode=mode.dataset.acctMode;applyAuthMode();return;}
  const tab=event.target.closest('[data-acct-tab]');
  if(tab){fanData.tab=tab.dataset.acctTab;renderAcctTabs();if(fanData.tab==='settings')renderPushState();return;}
  const lang=event.target.closest('[data-acct-lang]');
  if(lang){setLang(lang.dataset.acctLang);return;}
  if(event.target.closest('#acct-push-disable')){disablePush();return;}
  if(event.target.closest('#enable-browser-notifications')){setTimeout(()=>{if(fanData.tab==='settings')renderPushState();},1500);return;}
  if(event.target.closest('#fan-logout')){fanData.token='';fanData.loaded=false;fanData.me=null;fanData.tab='profile';fanData.unread=0;return;}
  const read=event.target.closest('[data-acct-read]');
  if(read)markNotificationRead(read.dataset.acctRead);
 });
 fanSectionEl.addEventListener('change',event=>{
  if(event.target.id==='acct-theme'){
   const v=event.target.value,shared=acctQs('#app-theme');
   if(shared){shared.value=v;shared.dispatchEvent(new Event('change'));}
   else{document.documentElement.dataset.theme=v;localStorage.setItem('kooora-theme',v);}
  }
 });
}
window.KoooraAccount={mount:mountAccount,refresh:refreshAccount};
