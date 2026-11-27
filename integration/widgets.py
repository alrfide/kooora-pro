"""Phase 8 embeddable web widgets.

Two deliberately tiny pages, served by the main gateway:

- ``/widget/today`` — server-rendered from the stored match catalogue
  (the same rows the app and the Phase 7 pages read). Picks today's
  matches (UTC); when the store holds none for today it falls back to
  the nearest match day and *says so on the widget* — it never invents
  fixtures.
- ``/widget/favorites`` — a static shell whose inline script reads the
  fan's existing local token (``kooora-fan-token``, the same key the
  app uses) and calls the authenticated ``/api/personalized/home``
  feed. Signed-out visitors get an Arabic sign-in prompt instead of
  data. No favourites ever leave the fan's own browser session.

Both pages are iframe-embeddable: the gateway relaxes its global
``X-Frame-Options: DENY`` for these two paths only and sends
``Content-Security-Policy: frame-ancestors *`` instead (see
``Handler.end_headers`` in the API server). Every other path keeps
DENY. Each widget carries a small "KOOORA PRO" attribution link back
to the app, as embeddable widgets should.
"""
from __future__ import annotations

import html

_LIVE_STATUSES = {'1H', '2H', 'HT', 'ET', 'BT', 'P', 'LIVE', 'INPROGRESS'}
_STATUS_AR = {
    'NS': 'لم تبدأ', 'FT': 'انتهت', 'AET': 'انتهت (وقت إضافي)',
    'PEN': 'انتهت (ركلات ترجيح)', 'HT': 'استراحة', '1H': 'الشوط الأول',
    '2H': 'الشوط الثاني', 'ET': 'وقت إضافي', 'P': 'ركلات ترجيح',
    'LIVE': 'مباشر', 'POSTPONED': 'مؤجلة', 'CANCELLED': 'ملغاة',
    'SUSPENDED': 'موقوفة', 'TBD': 'يُحدد لاحقاً',
}

_STYLE = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:#050d18;color:#eef6fb;font:14px/1.5 "Inter",system-ui,-apple-system,"Segoe UI",Tahoma,Arial,sans-serif}
.wrap{max-width:560px;margin:0 auto;padding:12px}
h1{font-size:16px;margin:2px 0 4px;font-weight:800;letter-spacing:.2px}
h1 b{color:#2ee6a8}
.note{color:#93a9bb;font-size:12px;margin:0 0 10px}
.row{display:flex;align-items:center;gap:8px;background:#0c1e30;border:1px solid rgba(148,184,214,.16);border-radius:12px;padding:9px 11px;margin:0 0 8px;text-decoration:none;color:inherit}
.row:hover{border-color:rgba(46,230,168,.55)}
.league{flex:0 0 100%;color:#93a9bb;font-size:11px}
.teams{flex:1;display:flex;flex-direction:column;gap:2px;min-width:0}
.team{display:flex;align-items:center;gap:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.team img{width:18px;height:18px;object-fit:contain}
.score{font-weight:800;color:#2ee6a8;min-width:52px;text-align:center}
.when{color:#93a9bb;font-size:12px;min-width:52px;text-align:center}
.badge{font-size:11px;border:1px solid rgba(148,184,214,.32);border-radius:999px;padding:2px 8px;color:#93a9bb;white-space:nowrap}
.badge.live{color:#fff;background:#ff5252;border-color:#ff5252;font-weight:700}
.badge.demo{color:#ffb648;border-color:#ffb648}
.empty{color:#93a9bb;background:#0c1e30;border:1px dashed rgba(148,184,214,.32);border-radius:12px;padding:14px;text-align:center}
.attribution{display:block;text-align:center;color:#93a9bb;font-size:12px;text-decoration:none;margin-top:10px}
.attribution b{color:#2ee6a8}
.cta{display:inline-block;background:#2ee6a8;color:#04160d;font-weight:700;border-radius:10px;padding:9px 16px;text-decoration:none;margin-top:8px}
.center{text-align:center}
.skip-link{position:absolute;right:-9999px;top:0;background:#2ee6a8;color:#04160d;font-weight:700;padding:10px 16px;border-radius:0 0 10px 0;z-index:10}
.skip-link:focus{right:0}
"""


def _esc(value) -> str:
    return html.escape(str(value if value is not None else ''), quote=True)


def _match_date(match: dict) -> str:
    kickoff = str(match.get('kickoff') or '')
    return kickoff[:10] if len(kickoff) >= 10 else ''


def pick_widget_day(matches: list[dict], today: str):
    """Choose which day the today-widget shows.

    Returns ``(rows, date_str, is_today)``: today's rows when the store
    has any, else the nearest future match day, else the most recent
    past match day, else ``([], today, True)``.
    """
    by_day: dict[str, list[dict]] = {}
    for match in matches:
        day = _match_date(match)
        if day:
            by_day.setdefault(day, []).append(match)
    if not by_day:
        return [], today, True
    if today in by_day:
        chosen, is_today = today, True
    else:
        future = sorted(d for d in by_day if d > today)
        past = sorted(d for d in by_day if d < today)
        chosen, is_today = (future[0], False) if future else (past[-1], False)
    rows = sorted(by_day[chosen], key=lambda m: str(m.get('kickoff') or ''))
    return rows, chosen, is_today


def _status_badge(match: dict) -> str:
    status = str(match.get('status') or '')
    label = _STATUS_AR.get(status.upper(), status)
    if status.upper() in _LIVE_STATUSES:
        minute = match.get('minute')
        text = f"مباشر {minute}′" if minute is not None else 'مباشر'
        return f'<span class="badge live">{_esc(text)}</span>'
    return f'<span class="badge">{_esc(label)}</span>'


def _team_html(name, logo) -> str:
    img = ''
    if logo:
        img = f'<img src="{_esc(logo)}" alt="" loading="lazy" onerror="this.remove()">'
    return f'<span class="team">{img}{_esc(name)}</span>'


def render_today_widget(matches: list[dict], date_str: str, is_today: bool, base: str) -> str:
    """Server-rendered compact list for one match day."""
    base = (base or '').rstrip('/')
    title = 'مباريات اليوم' if is_today else f'مباريات {html.escape(date_str)}'
    note = '' if is_today else '<p class="note">لا مباريات مجدولة اليوم في البيانات المخزّنة — هذه أقرب مباريات متاحة.</p>'
    rows = []
    last_league = None
    for match in matches:
        league = str(match.get('league') or '')
        league_row = ''
        if league != last_league:
            league_row = f'<span class="league">{_esc(league)}</span>'
            last_league = league
        home_score, away_score = match.get('home_score'), match.get('away_score')
        if home_score is not None and away_score is not None:
            middle = f'<span class="score">{_esc(home_score)} - {_esc(away_score)}</span>'
        else:
            kickoff = str(match.get('kickoff') or '')
            middle = f'<span class="when">{_esc(kickoff[11:16] if len(kickoff) >= 16 else '')}</span>'
        demo = '<span class="badge demo">DEMO</span>' if match.get('demo') else ''
        rows.append(
            f'<a class="row" href="{_esc(base)}/match/{_esc(match.get("id"))}" target="_blank" rel="noopener">'
            f'{league_row}<span class="teams">{_team_html(match.get("home"), match.get("home_logo"))}'
            f'{_team_html(match.get("away"), match.get("away_logo"))}</span>{middle}{_status_badge(match)}{demo}</a>'
        )
    body_rows = ''.join(rows) if rows else '<p class="empty">لا توجد مباريات مخزّنة لهذا اليوم.</p>'
    return (
        '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="refresh" content="60">'
        f'<title>KOOORA PRO — {title}</title><style>{_STYLE}</style></head><body><a class="skip-link" href="#main">تخطَّ إلى المحتوى الرئيسي</a><main class="wrap" id="main">'
        f'<h1>KOOORA <b>PRO</b> · {title}</h1>{note}{body_rows}'
        f'<a class="attribution" href="{_esc(base)}/" target="_blank" rel="noopener">مدعوم من <b>KOOORA PRO</b> — كرة القدم بلا حدود</a>'
        '</main></body></html>'
    )


_FAVORITES_SCRIPT = """
const BASE=__BASE_JSON__;
const root=document.getElementById('fav-root');
function esc(s){return String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function token(){try{return localStorage.getItem('kooora-fan-token')||sessionStorage.getItem('kooora-fan-token')||'';}catch(_){return '';}}
function signIn(message){
 root.innerHTML='<div class="empty center"><p>'+esc(message)+'</p><a class="cta" href="'+BASE+'/#fan" target="_blank" rel="noopener">افتح كووورة برو وسجّل الدخول</a></div>';
}
async function load(){
 const t=token();
 if(!t){signIn('سجّل الدخول إلى حساب المشجع في كووورة برو لتظهر هنا مباريات فرقك وبطولاتك المفضلة.');return;}
 try{
  const response=await fetch('/api/personalized/home',{headers:{Authorization:'Bearer '+t}});
  if(response.status===401){signIn('انتهت جلستك. سجّل الدخول من جديد في كووورة برو ثم حدّث هذه الأداة.');return;}
  const data=await response.json();
  if(!response.ok)throw Error(data.error||'تعذر التحميل');
  const items=Array.isArray(data.items)?data.items:[];
  if(!items.length){
   root.innerHTML='<p class="empty">'+(data.personalized?'لا مباريات قادمة أو حديثة لفرقك المفضلة في الكتالوج المخزّن حالياً.':'تابع فرقاً أو بطولات من التطبيق أولاً لتظهر مبارياتها هنا.')+'</p>';
   return;
  }
  root.innerHTML=items.map(m=>'<a class="row" href="'+BASE+'/match/'+encodeURIComponent(m.id)+'" target="_blank" rel="noopener"><span class="teams"><span class="team">'+esc(m.home)+'</span><span class="team">'+esc(m.away)+'</span></span><span class="when">'+esc((m.kickoff||'').slice(0,10))+'<br>'+esc(m.league||'')+'</span><span class="badge">'+esc(m.status||'')+'</span></a>').join('');
 }catch(error){
  root.innerHTML='<p class="empty">تعذّر تحميل مبارياتك المفضلة الآن. حاول بعد قليل.</p>';
 }
}
load();setInterval(load,60000);
"""


def render_favorites_widget(base: str) -> str:
    """Static shell + inline script; favourites stay in the fan's browser."""
    import json as _json
    base = (base or '').rstrip('/')
    script = _FAVORITES_SCRIPT.replace('__BASE_JSON__', _json.dumps(base))
    return (
        '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>KOOORA PRO — مفضلتي</title>'
        f'<style>{_STYLE}</style></head><body><a class="skip-link" href="#main">تخطَّ إلى المحتوى الرئيسي</a><main class="wrap" id="main">'
        '<h1>KOOORA <b>PRO</b> · مباريات فرقي المفضلة</h1>'
        '<div id="fav-root"><p class="empty">جارٍ تحميل مبارياتك المفضلة…</p></div>'
        f'<a class="attribution" href="{_esc(base)}/" target="_blank" rel="noopener">مدعوم من <b>KOOORA PRO</b> — كرة القدم بلا حدود</a>'
        f'</main><script>{script}</script></body></html>'
    )
