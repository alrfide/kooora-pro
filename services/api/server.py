#!/usr/bin/env python3
"""KOOORA PRO gateway: SQLite catalogue, licensed API-Football adapter and SSE updates."""
from __future__ import annotations
import hashlib, hmac, json, os, re, secrets, sqlite3, threading, time, urllib.parse, urllib.request
from datetime import date, timedelta
from contextlib import contextmanager
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from services.api.connectors.rest import RestConfig
from services.api.persistence import CanonicalStore
from services.api.global_hub import GlobalDataHub
from services.api import player_data as player_data_module
from services.api import ratings as ratings_module
from services.api import analytics as analytics_module
from services.api.cache.redis_cache import Cache
from services.api.cache.response_cache import ResponseCache
from services.api import env as env_config
from services.api.textutil import fold_accents, fold_search, search_expansions, search_match
from services.api.arabic_names import arabic_names, contains_arabic
from services.api.http import cache_policy
from services.api.auth.session_store import SessionStore
from services.api.persistence.postgres_probe import probe as postgres_probe
from services.api.db import PrimaryStore
from services.api.stream.event_bus import EventBus
from services.api.providers import espn as espn_provider
from services.api.engine import FreeSportsDataEngine, DomainCache, ProviderHealth
from services.api.broadcast_guide import BroadcastGuide
from services.api import push_delivery
from services.api import monetization
from services.api import seo_pages
from services.api import widgets as widgets_module
from services.api import newsroom
from services.api import team_hub as team_hub_module
from services.api.admin import auth as admin_auth
from services.api.http.routes import ROUTER as V1_ROUTER
from services.api.http.dispatch import dispatch_versioned

ROOT=Path(__file__).resolve().parents[2]
# Phase 8: validate the whole environment before any subsystem reads it.
ENVIRONMENT=env_config.validate()
DB=Path(os.getenv('DATABASE_PATH', ROOT/'database/kooora.db'))
CANONICAL_DB=Path(os.getenv('CANONICAL_DATABASE_PATH', ROOT/'database/canonical.db'))
BROADCAST_GUIDE_PATH=Path(os.getenv('BROADCAST_GUIDE_PATH', ROOT/'database/broadcast_guide.json'))
# Primary application store (Iteration 48): SQLite by default; PostgreSQL
# when KOOORA_PRIMARY_BACKEND=postgres and PRIMARY_DATABASE_URL/POSTGRES_URL is set.
PRIMARY_STORE=PrimaryStore(DB)
PORT=env_config.integer('PORT',8080,minimum=1,maximum=65535); API_KEY=os.getenv('APIFOOTBALL_KEY','').strip()
ADMIN_USER=os.getenv('ADMIN_USERNAME','admin')
ADMIN_HASH=os.getenv('ADMIN_PASSWORD_PBKDF2','').strip()
ADMIN_ACCOUNTS=env_config.json_object('ADMIN_ACCOUNTS_JSON')
# Deliberate demo data: clearly labelled and never reported as live.
DEMO=[
 {'id':'demo-001','league':'Premier League','country':'England','home':'Arsenal','away':'Chelsea','home_score':None,'away_score':None,'status':'NS','minute':None,'kickoff':'2026-11-11T17:30:00Z','demo':True,'events':[]},
 {'id':'demo-002','league':'La Liga','country':'Spain','home':'Real Madrid','away':'Barcelona','home_score':2,'away_score':1,'status':'FT','minute':90,'kickoff':'2026-11-10T20:00:00Z','demo':True,'events':[]},
 {'id':'demo-003','league':'Serie A','country':'Italy','home':'Inter','away':'AC Milan','home_score':None,'away_score':None,'status':'NS','minute':None,'kickoff':'2026-11-12T19:45:00Z','demo':True,'events':[]},
]
LOCK=threading.RLock(); STREAM_CONDITION=threading.Condition(); STREAM_REVISION=0
_INDEX_SHELL_CACHE={}
METRICS_LOCK=threading.Lock(); HTTP_REQUESTS=0; HTTP_ERRORS=0
APP_CACHE=Cache(prefix='kooora:api:', default_ttl=env_config.integer('API_CACHE_TTL',20,minimum=0))
RESPONSE_CACHE=ResponseCache(ttl=env_config.integer('API_HTTP_TTL',20,minimum=0))
# Egress guard (2026-12-11): search answers are stored-data only and
# each uncached search reads three catalogues; 300 s (the intelligence
# TTL) instead of 30 s cuts repeat-search transfers ~10x. Match
# status inside results may lag minutes -- acceptable, search is not
# a live-scores surface.
SEARCH_CACHE_TTL=env_config.integer('SEARCH_CACHE_TTL',300,minimum=0)

REQUIRE_SHARED_SESSIONS=env_config.boolean('SESSION_STORE_REQUIRE_REDIS',False)
REQUIRE_DISTRIBUTED_EVENTS=env_config.boolean('STREAM_EVENTS_REQUIRE_REDIS',False)
DISTRIBUTED_MODE=env_config.multi_instance()
STREAM_BUS=EventBus(require_redis=REQUIRE_DISTRIBUTED_EVENTS)
TOKENS=SessionStore("kooora:admin:sessions:", require_redis=REQUIRE_SHARED_SESSIONS)
USER_TOKENS=SessionStore("kooora:user:sessions:", require_redis=REQUIRE_SHARED_SESSIONS); FAILURES={}; USER_FAILURES={}; USER_REGISTRATIONS={}; COMMUNITY_RATE={}; PROVIDER_CACHE={'at':0,'items':None,'error':None}; CACHE_TTL=env_config.integer('PROVIDER_CACHE_SECONDS',30,minimum=0)
ESPN_CACHE={'at':0,'items':None,'error':None}
# Match-logo enrichment: many stored records (e.g. football-json history)
# carry no home_logo/away_logo at all, while the canonical store holds a
# badge for its clubs (TheSportsDB). Fill ONLY the missing fields from
# that badge map (keyed by canonical team_key, aliases included); items
# are shallow-copied before any change so provider caches are never
# mutated. The map rebuilds at most once an hour, and any store failure
# leaves the items untouched.
_BADGE_MAP={'at':0.0,'map':{}}
_BADGE_KEY_MEMO={}
def _badge_key(name):
 key=_BADGE_KEY_MEMO.get(name)
 if key is None:
  from services.api.providers.identity import team_key
  key=team_key(name);_BADGE_KEY_MEMO[name]=key
 return key
def _team_badge_map():
 now=time.time()
 if _BADGE_MAP['map'] and now-_BADGE_MAP['at']<3600:return _BADGE_MAP['map']
 try:
  store=CanonicalStore(CANONICAL_DB);badges={};offset=0
  while True:
   page,total=store.search_entities('team','',limit=100,offset=offset)
   for item in page:
    attrs=item.get('attributes') or {};badge=attrs.get('badge') or attrs.get('logo')
    if not badge:continue
    for name in [item.get('display_name')]+list(attrs.get('aliases') or []):
     if name:badges.setdefault(_badge_key(name),badge)
   offset+=len(page)
   if not page or offset>=total:break
  if badges:_BADGE_MAP.update(at=now,map=badges)
  return badges
 except Exception:
  return _BADGE_MAP['map']
def _enrich_match_logos(items):
 if not any(isinstance(m,dict) and (not m.get('home_logo') or not m.get('away_logo')) for m in items):return items
 badges=_team_badge_map()
 if not badges:return items
 out=[]
 for m in items:
  if isinstance(m,dict) and (not m.get('home_logo') or not m.get('away_logo')):
   home_logo=m.get('home_logo') or badges.get(_badge_key(m.get('home')))
   away_logo=m.get('away_logo') or badges.get(_badge_key(m.get('away')))
   if home_logo!=m.get('home_logo') or away_logo!=m.get('away_logo'):
    m=dict(m);m['home_logo']=home_logo;m['away_logo']=away_logo
  out.append(m)
 return out
# Home-stadium enrichment for SEO match pages: stored history records
# (football-json) carry no venue at all, which left the SportsEvent
# JSON-LD without the "location" field Google Search Console requires.
# A match is played at its HOME team's stadium, and the canonical
# store holds that stadium (TheSportsDB metadata: venue +
# venue_location) for its clubs. Fill ONLY a missing venue, keyed by
# canonical team_key (aliases included); the match dict is shallow-
# copied before any change so the shared SEO context is never mutated.
# The map rebuilds at most once an hour; any store failure leaves the
# match untouched.
# Static venue fallback (audit cycle 101, 2026-12-01): clubs whose
# identity the weekly TheSportsDB sync provably cannot resolve, so no
# canonical row ever exists for them in a fresh store and the venue map
# stays empty for them. Values are the provider's own fields from the
# verified lookupteam payload (idTeam 134299; see
# audit/fix_atletico_mg_canonical.py) — nothing invented. Store data
# always wins: static entries fill ONLY keys the store did not provide.
_KNOWN_VENUES={
 'Atlético-MG':{'venue':'Arena MRV','venue_location':'Belo Horizonte, Brazil'},
 'Atlético Mineiro':{'venue':'Arena MRV','venue_location':'Belo Horizonte, Brazil'},
 'Clube Atlético Mineiro':{'venue':'Arena MRV','venue_location':'Belo Horizonte, Brazil'},
}
_VENUE_MAP={'at':0.0,'map':{}}
def _team_venue_map():
 now=time.time()
 if _VENUE_MAP['map'] and now-_VENUE_MAP['at']<3600:return _VENUE_MAP['map']
 try:
  store=CanonicalStore(CANONICAL_DB);venues={};offset=0
  while True:
   page,total=store.search_entities('team','',limit=100,offset=offset)
   for item in page:
    attrs=item.get('attributes') or {};venue=attrs.get('venue')
    if not venue:continue
    entry={'venue':venue}
    if attrs.get('venue_location'):entry['venue_location']=attrs['venue_location']
    for name in [item.get('display_name')]+list(attrs.get('aliases') or []):
     if name:venues.setdefault(_badge_key(name),entry)
   offset+=len(page)
   if not page or offset>=total:break
  for _name,_entry in _KNOWN_VENUES.items():
   venues.setdefault(_badge_key(_name),_entry)
  if venues:_VENUE_MAP.update(at=now,map=venues)
  return venues
 except Exception:
  return _VENUE_MAP['map']
def _enrich_match_venue(match):
 if not isinstance(match,dict) or match.get('venue'):return match
 venues=_team_venue_map()
 if not venues:return match
 entry=venues.get(_badge_key(match.get('home')))
 if not entry:return match
 out=dict(match);out['venue']=entry['venue']
 if entry.get('venue_location') and not out.get('venue_location'):
  out['venue_location']=entry['venue_location']
 return out
SEO_CONTEXT_CACHE={'at':0,'data':None,'invalidated_at':0.0}
# Neon quota diagnosis (audit cycle 17, 2026-11-30): the 6.4 GB transfer
# overrun came from re-reading the stores on every request — the SEO
# context (a full matches-table scan + full lineup scan) was rebuilt on
# every deep-link render because save_match() cleared it on every write
# and the ESPN refresh writes ~350 matches every 30 s; the intelligence
# boards below re-derive from full scans with no cache at all. Both are
# snapshots of slowly-changing stored data, so they share one 5-minute
# bound: SEO pages and derived boards may be at most 5 minutes stale.
SEO_CONTEXT_TTL=300
INTELLIGENCE_TTL=300
# Audit cycle 131: /sitemap.xml rebuilt its groups from a full stored-data
# scan on nearly every hit -- _seo_groups / sitemap_xml / sitemap_child_xml
# stored results with no explicit TTL, inheriting the 20 s API default
# (live: 4.7-5.5 s cold, ~0.5 s warm). A sitemap is a discovery hint, not
# a live surface, so groups + rendered XML live 30 min (one maintenance-
# tick cadence); newsroom publish/archive still invalidates seo:groups at
# once, and a new match appears in the sitemap at most one tick late.
SEO_SITEMAP_TTL=1800
ESPN_DAYS_BACK=env_config.integer('ESPN_DAYS_BACK',3,minimum=0); ESPN_DAYS_FORWARD=env_config.integer('ESPN_DAYS_FORWARD',7,minimum=0)

# Phase 11 audit fix: provider refreshes used to run synchronously under
# the request LOCK, so at every cache-TTL boundary concurrent /api/matches
# requests queued behind a full multi-league fetch and could hit client
# timeouts under load. Refresh is now stale-while-revalidate: when cached
# items exist (even past TTL) they are served immediately and a single
# background thread refreshes them; only a cold cache (no items at all)
# still fetches synchronously on the request path.
REFRESHING={'espn':False,'api-football':False}
REFRESH_GUARD=threading.Lock()
# Audit cycle 274 (2026-12-07): the live list is demand-driven only — at
# low-traffic hours no request arrives to trigger the stale-while-
# revalidate refresh, so /api/matches?status=live froze at 62' while the
# match centre (fresh per request) showed 90'. A daemon loop re-checks
# the ESPN cache on a fixed cadence and spawns the same refresh the
# request path uses; the REFRESHING guard still allows at most one
# refresh at a time. A refresh flagged for >10 min is presumed hung
# (a network call without a timeout, or a stalled save) and the guard
# is released so the next tick can retry — the hung thread, if it ever
# returns, only overwrites the cache with a fresh snapshot (idempotent
# upserts), so the reset is safe.
REFRESH_STARTED={'espn':0.0,'api-football':0.0}
REFRESH_STUCK_SECONDS=600
LIVE_REFRESH_INTERVAL=env_config.integer('LIVE_REFRESH_INTERVAL',300,minimum=60)
LIVE_REFRESH_LOOP={'started':False}
def _spawn_refresh(kind,work):
 with REFRESH_GUARD:
  if REFRESHING[kind]:
   if time.time()-REFRESH_STARTED[kind]>REFRESH_STUCK_SECONDS:
    print(f'{kind} background refresh stuck for >{REFRESH_STUCK_SECONDS}s; releasing guard to retry')
    REFRESHING[kind]=False
   else:return False
  REFRESHING[kind]=True;REFRESH_STARTED[kind]=time.time()
 def runner():
  try:work()
  except Exception as e:
   (ESPN_CACHE if kind=='espn' else PROVIDER_CACHE)['error']=str(e)
   print(f'{kind} background refresh error:',e)
  finally:
   with REFRESH_GUARD:REFRESHING[kind]=False;REFRESH_STARTED[kind]=0.0
 threading.Thread(target=runner,daemon=True,name=f'kooora-{kind}-refresh').start()
 return True
def _maybe_refresh_live():
 """One tick of the periodic live refresher (also unit-testable).

 Spawns the ESPN refresh when the cache is empty (cold boot) or older
 than LIVE_REFRESH_INTERVAL; otherwise a no-op. Only in live ESPN
 mode; demo/stored mode has nothing to refresh from.
 """
 if not espn_enabled():return False
 if ESPN_CACHE['items'] is not None and time.time()-ESPN_CACHE['at']<LIVE_REFRESH_INTERVAL:return False
 return _spawn_refresh('espn',_refresh_espn_cache)
def _live_refresh_loop():
 while True:
  try:_maybe_refresh_live()
  except Exception as e:print('live refresh loop error:',e)
  time.sleep(60)
def _start_live_refresh_loop():
 if LIVE_REFRESH_LOOP['started']:return False
 LIVE_REFRESH_LOOP['started']=True
 threading.Thread(target=_live_refresh_loop,daemon=True,name='kooora-live-refresh').start()
 return True
# Audit cycle 123: the SEO context (below) gets the same stale-while-
# revalidate treatment as the provider caches — a stale context is
# served at once and a single background thread rebuilds it.
SEO_REFRESH={'busy':False}
SEO_REFRESH_GUARD=threading.Lock()
def _rebuild_seo_context():
 """Rebuild the stored-data SEO context from the stores (full scan).

 Extracted from Handler._seo_context so a background thread can run
 it; the rebuild itself still takes LOCK, exactly as before.
 """
 with LOCK:
  with connect() as c:
   matches=seo_pages.load_matches(c)
   teams=seo_pages.build_team_directory(c,matches)
   leagues=seo_pages.build_league_directory(c,matches)
   # Audit cycle 121: rows for players known only from stored goal
   # events, so their SEO pages resolve (the index seeds them).
   event_rows=_events_table_rows(c)
  matches_by_id={str(m.get('id')):m for m in matches}
  store=CanonicalStore(CANONICAL_DB)
  players=seo_pages.build_player_index(store,matches_by_id,
                                       extra_events=event_rows)
  SEO_CONTEXT_CACHE.update(at=time.time(),data=(matches,matches_by_id,teams,leagues,players))
  return matches,matches_by_id,teams,leagues,players,store
def _spawn_seo_refresh():
 """Start one background SEO-context rebuild; False if one runs."""
 with SEO_REFRESH_GUARD:
  if SEO_REFRESH['busy']:return False
  SEO_REFRESH['busy']=True
 def runner():
  try:_rebuild_seo_context()
  except Exception as e:print('seo background refresh error:',e)
  finally:
   with SEO_REFRESH_GUARD:SEO_REFRESH['busy']=False
 threading.Thread(target=runner,daemon=True,name='kooora-seo-refresh').start()
 return True
def _refresh_espn_cache():
 out=espn_provider.fetch_fixtures(espn_provider.configured_leagues(),ESPN_DAYS_BACK,ESPN_DAYS_FORWARD)
 ESPN_CACHE.update(at=time.time(),items=out,error=None)
 APP_CACHE.set('provider:espn_matches',{'items':out},CACHE_TTL)
 with connect() as c:
  for m in out:save_match(c,m,'espn')
 # Phase 2 cache policy: standings are invalidated when a refresh
 # stores new results, on top of their 15-minute freshness window.
 ENGINE.note_results_changed()
 publish_stream_change('provider_refresh')
def _refresh_api_football_cache():
 req=urllib.request.Request('https://v3.football.api-sports.io/fixtures?live=all',headers={'x-apisports-key':API_KEY,'User-Agent':'KOOORA-PRO/1.0'})
 with urllib.request.urlopen(req,timeout=12) as r:payload=json.load(r)
 out=[]
 for x in payload.get('response',[]):
  f=x['fixture'];t=x['teams'];g=x['goals'];l=x['league'];st=f['status']
  out.append({'id':str(f['id']),'league':l['name'],'country':l['country'],'home':t['home']['name'],'away':t['away']['name'],'home_score':g['home'],'away_score':g['away'],'status':st['short'],'minute':st.get('elapsed'),'kickoff':f['date'],'demo':False,'events':[]})
 PROVIDER_CACHE.update(at=time.time(),items=out,error=None)
 APP_CACHE.set('provider:live_matches',{'items':out},CACHE_TTL)
 with connect() as c:
  for m in out:save_match(c,m,'api-football')
 publish_stream_change('provider_refresh')
# --- Phase 2: FreeSportsDataEngine facade -------------------------------
# Handlers reach provider data through the engine (per-domain cache
# policy, retry with backoff, provider health) instead of calling
# provider modules directly. Fetchers resolve espn_provider attributes
# at call time so tests stub them exactly as before. Cache keys keep
# the historical APP_CACHE names for standings/news/summary so existing
# invalidation keeps working; freshness is governed by the engine's
# per-domain policy (standings 15 min, news 30 min, finished-match
# summaries 24 h), not the old flat 30 s TTL.
def _engine_cache_key(domain,key):
 if domain=='standings':return 'provider:espn_standings:'+key
 if domain=='news':return 'provider:espn_news:'+key
 if domain in ('match_summary','match_summary_final'):return 'provider:espn_summary:'+key
 return 'engine:'+domain+':'+key
def _stored_match_payloads():
 with connect() as c:return [json.loads(r['payload']) for r in c.execute('SELECT payload FROM matches ORDER BY kickoff')]
_JSON1_OK=None
def _json1_ok(c):
 # SQLite JSON1 lets the catalogue indexes extract just the name
 # fields from match payloads inside SQL instead of json.loads-ing
 # every full payload in Python. Probed once per process; the Python
 # fallback below preserves exact semantics where JSON1 is missing.
 global _JSON1_OK
 if _JSON1_OK is None:
  try:c.execute("SELECT json_extract('{\"a\":1}','$.a')").fetchone();_JSON1_OK=True
  except Exception:_JSON1_OK=False
 return _JSON1_OK
def _teams_index():
 # Phase 6: /api/teams used to derive names by parsing every stored
 # match payload per request. The payload is the semantic source of
 # truth, so the same set is now extracted SQL-side via JSON1 and
 # cached by the engine under team_metadata (24 h).
 with connect() as c:
  if _json1_ok(c):
   names={r[0] for r in c.execute("SELECT json_extract(payload,'$.home') FROM matches UNION SELECT json_extract(payload,'$.away') FROM matches")}
  else:
   names=set()
   for r in c.execute('SELECT payload FROM matches'):
    m=json.loads(r['payload']);names.add(m.get('home'));names.add(m.get('away'))
 return sorted(x for x in names if x)
def _leagues_index():
 # Phase 6: same fix for /api/leagues — distinct (league, country)
 # pairs, tuple-sorted.
 with connect() as c:
  if _json1_ok(c):
   pairs={(r[0],r[1]) for r in c.execute("SELECT json_extract(payload,'$.league'),json_extract(payload,'$.country') FROM matches")}
  else:
   pairs={(m.get('league',''),m.get('country','')) for m in (json.loads(r['payload']) for r in c.execute('SELECT payload FROM matches'))}
 return [{'name':n or '','country':co or ''} for n,co in sorted(pairs,key=lambda t:(t[0] or '',t[1] or ''))]
def _health_sink(event):
 # Provider failures are persisted into the canonical store's
 # sync_run/sync_error tables (audit §D.1); successes stay in the
 # in-process health snapshot on /api/health. Best-effort by design.
 if event.get('ok'):return
 try:
  store=CanonicalStore(CANONICAL_DB)
  run_id=store.start_sync(str(event.get('provider')),'provider-health')
  store.add_sync_error(run_id,str(event.get('provider')),str(event.get('error') or 'provider fetch failed'))
  store.finish_sync(run_id,'failed')
 except Exception:pass
ENGINE=FreeSportsDataEngine(
 cache=DomainCache(APP_CACHE,key_for=_engine_cache_key),
 health=ProviderHealth(sink=_health_sink),
 standings_fetcher=lambda slug: espn_provider.parse_standings(espn_provider.fetch_standings(slug),slug),
 news_fetcher=lambda slug,limit: espn_provider.parse_news(espn_provider.fetch_news(slug,limit),slug,limit),
 summary_fetcher=lambda slug,event_id: espn_provider.parse_summary(espn_provider.fetch_summary(slug,event_id),slug,event_id),
 teams_fetcher=_teams_index,
 leagues_fetcher=_leagues_index,
 store_matches=_stored_match_payloads)
# --- Iteration 50: SEO, sharing and analytics readiness -------------------
# PUBLIC_DOMAIN is the canonical public host (scheme optional). The literal
# placeholder shipped in .env.example is treated as "not configured".
PUBLIC_DOMAIN_PLACEHOLDER='kooora.example.com'
SEO_PLACEHOLDER_BASE='https://kooora.example.com'
SEO_TTL=env_config.integer('API_CACHE_TTL',20,minimum=0)
def _search_rank(item,needle):
 """Relevance rank of one /api/search result against the folded term.

 Daily audit cycle 109 (2026-12-03): the old sort was (type, name), so
 'messi' returned Junior Messias before Lionel Messi and a match whose
 team merely contains the term outranked the player searched for.
 Ranks: 0 exact full-name match, 1 a whole word equals the term,
 2 a word (or the whole name) starts with the term, 3 any other
 substring match, 4 no name at all. Matches rank on the best of
 home / away / league. Type and folded name only break ties, so the
 order stays deterministic.
 """
 names=[]
 if item.get('type')=='match':
  names=[str(item.get('home') or ''),str(item.get('away') or ''),str(item.get('league') or '')]
 else:names=[str(item.get('name') or '')]
 best=4
 for raw in names:
  folded=fold_search(raw).strip()
  needle=fold_search(needle)
  if not folded:continue
  if folded==needle:rank=0
  elif needle in folded.split():rank=1
  elif any(w.startswith(needle) for w in folded.split()) or folded.startswith(needle):rank=2
  else:rank=3
  best=min(best,rank)
 return best
def _stored_league_id(value):
 """Resolve a league slug, display name or stored id to the stored
 league id ('league:<canonical-name>').

 Audit cycle 115 (2026-12-03): the reverse of the trap cycles 113/114
 closed for standings/matches/news/rankings, where `league_id` was the
 ignored parameter name. On /api/predictions/* and /api/ratings/elo
 the filter reads `league_id` only, and it is compared exactly against
 the stored id column — so a caller passing `league=ger.1` got the
 unfiltered all-leagues result, and a caller passing the slug as
 `league_id=ger.1` got a silently empty result (0 predictions, null
 metrics / 0 Elo teams). resolve_league already maps all three forms
 (slug, display name, stored id) to one ESPN slug, and the stored id
 is built from the canonical display name exactly as save_match builds
 it ('league:' + name.lower().replace(' ', '-')). Unresolvable values
 keep the old exact comparison (no new error mode).
 """
 if not value:
  return None
 slug=espn_provider.resolve_league(str(value).strip())
 if slug:
  return 'league:'+espn_provider.LEAGUES[slug][0].lower().replace(' ','-')
 return str(value).strip()
def public_base_url(host=None,forwarded_proto=None):
 """Resolve the public base URL for canonical / sitemap / robots links.

 Priority: PUBLIC_DOMAIN env (placeholder value ignored) -> the request
 Host header (X-Forwarded-Proto honoured for the scheme) -> '' so callers
 fall back to relative URLs. Read at request time so deployments and
 tests can change it without a restart."""
 raw=(os.getenv('PUBLIC_DOMAIN','') or '').strip().rstrip('/')
 if raw and PUBLIC_DOMAIN_PLACEHOLDER not in raw:
  if '://' not in raw: raw='https://'+raw
  return raw
 if host:
  proto=(forwarded_proto or 'http').split(',')[0].strip() or 'http'
  return proto+'://'+host
 return ''
def analytics_endpoint():
 """Privacy-friendly pageview beacon target; empty means fully disabled."""
 return (os.getenv('ANALYTICS_ENDPOINT','') or '').strip()
# Minimal first-party beacon: one pageview per load / hash navigation, no
# cookies, no fingerprinting, no external script file. The endpoint is
# substituted as a JSON string literal when the shell is served.
ANALYTICS_SNIPPET=('<script data-kooora-analytics>(function(){'
 'var endpoint=__ANALYTICS_ENDPOINT__;'
 'function send(){try{var payload=JSON.stringify({event:"pageview",path:location.pathname+location.hash,referrer:document.referrer||"",ts:Date.now()});'
 'if(navigator.sendBeacon){navigator.sendBeacon(endpoint,new Blob([payload],{type:"application/json"}));}'
 'else{fetch(endpoint,{method:"POST",body:payload,headers:{"Content-Type":"application/json"},keepalive:true}).catch(function(){});}}catch(e){}}'
 'send();addEventListener("hashchange",send);})();</script>')
def espn_enabled():
 """Live ESPN mode is opt-in via DATA_PROVIDER=espn; default behaviour is unchanged."""
 return espn_provider.enabled()
# Match-status groups for /api/matches?status=<group>. Deliberately the
# same sets the frontend uses (apps/web/app.js LIVE_STATUSES /
# FINISHED_STATUSES) so the API and the UI agree on what "live" means.
_LIVE_STATUSES=frozenset({'1H','2H','HT','ET','BT','P','LIVE'})
_FINISHED_STATUSES=frozenset({'FT','AET','PEN'})
def provider_mode():
 return 'live' if espn_enabled() else ('api-football' if API_KEY else 'demo')
def publish_stream_change(reason='data_updated'):
 """Wake local SSE clients and publish a Redis invalidation for peer instances."""
 global STREAM_REVISION
 with STREAM_CONDITION:
  STREAM_REVISION+=1
  revision=STREAM_REVISION
  STREAM_CONDITION.notify_all()
 # A committed mutation must not leave stale anonymous responses in the
 # browser, CDN or Redis-backed response cache on any instance.
 try:
  RESPONSE_CACHE.invalidate_all()
 except Exception:
  pass
 try:
  STREAM_BUS.publish(reason,revision)
 except RuntimeError as exc:
  # The database mutation is already committed; readiness reports coordination failure.
  print('Redis stream event publication failed:',type(exc).__name__)
 return revision

@contextmanager
def connect():
 with PRIMARY_STORE.connect() as c:
  yield c
def topology_status():
 """Describe the active primary-store topology without inferring readiness.

 Multi-instance readiness (Iteration 48) requires BOTH a shared primary
 database (PostgreSQL) AND shared sessions (Redis-backed SessionStore).
 Anything less keeps the gate closed with the precise reason."""
 backend=PRIMARY_STORE.backend
 if DISTRIBUTED_MODE:
  if backend!='postgres':
   return {'mode':'multi_instance','primary_database':backend,'ready':False,
           'reason':'primary_database_not_shared'}
  sessions_shared=(TOKENS.backend=='redis' and USER_TOKENS.backend=='redis')
  if not sessions_shared:
   return {'mode':'multi_instance','primary_database':backend,'ready':False,
           'reason':'sessions_not_shared','session_backend':USER_TOKENS.backend}
  return {'mode':'multi_instance','primary_database':backend,'ready':True,
          'reason':None,'session_backend':USER_TOKENS.backend}
 return {'mode':'single_instance','primary_database':backend,'ready':True,
         'reason':None}

# Egress/latency guard (2026-12-11): /api/health measured ~4 s live
# because canonical counts + the postgres probe each open a fresh
# pooler connection (~3 s TCP+TLS+SCRAM) per call, and audit probes
# hit health every cycle. Cache both answers 30 s in-process;
# /api/health/ping stays the featherweight liveness path, and a
# store outage still surfaces within half a minute.
_HEALTH_CACHE={}
_HEALTH_CACHE_TTL=30

def _health_cached(key, producer):
 now=time.time()
 hit=_HEALTH_CACHE.get(key)
 if hit is None or now-hit[0]>=_HEALTH_CACHE_TTL:
  hit=(now,producer())
  _HEALTH_CACHE[key]=hit
 return hit[1]

def canonical_store_status():
 return _health_cached('canonical', _canonical_store_status_uncached)

def _canonical_store_status_uncached():
 try:
  store=CanonicalStore(CANONICAL_DB)
  return {'backend':store.backend,'ready':True,'counts':store.counts()}
 except Exception as exc:
  return {'backend':os.getenv('KOOORA_CANONICAL_BACKEND','sqlite'),'ready':False,
          'error':type(exc).__name__}

def postgres_probe_cached():
 return _health_cached('postgres', postgres_probe)

def ensure_user_premium_columns(c):
 """Phase 9: entitlement columns on users for stores created before
 monetization readiness. Fresh databases get them from the schema
 itself; PostgreSQL is covered by the migration's ADD COLUMN IF NOT
 EXISTS, SQLite needs the PRAGMA check below."""
 if PRIMARY_STORE.backend!='sqlite':return
 cols={r[1] for r in c.execute('PRAGMA table_info(users)')}
 if 'premium_until' not in cols:c.execute('ALTER TABLE users ADD COLUMN premium_until INTEGER')
 if 'premium_source' not in cols:c.execute('ALTER TABLE users ADD COLUMN premium_source TEXT')
def init_db():
 with connect() as c:
  c.executescript(PRIMARY_STORE.schema_sql())
  ensure_user_premium_columns(c)
  if c.execute('SELECT COUNT(*) FROM matches').fetchone()[0]==0:
   for m in DEMO: save_match(c,m,'demo')
def _record_event_id(match_id, event, ordinal):
    """Stable id for a record-carried event without a provider id."""
    def slug(value):
        return re.sub(r'[^0-9a-z]+', '-', str(value or '').strip().lower()).strip('-') or 'x'
    minute = event.get('minute')
    minute = str(minute).strip() if minute is not None else '0'
    return (f"{match_id}:record-event:{slug(minute)}:{slug(event.get('type'))}:"
            f"{slug(event.get('team'))}:{slug(event.get('player'))}:{ordinal}")

def _persist_record_events(c, m, source):
    """Persist goal events carried on the match record itself.

    Audit cycle 120: OpenLigaDB and football-json records carry real
    goal events (scorer + minute), and merge_match already unions them
    into the canonical payload — but save_match only stored the match
    row, never the events table. The centre timeline, top scorers /
    assists and the player rankings all read the events table, which
    was fed solely by ESPN summary ingestion; Bundesliga matches are
    OpenLigaDB-sourced, so their scorers were invisible everywhere
    (player rankings for ger.1 read 0 even with season=all, and a
    stored Bundesliga centre showed an empty timeline). ESPN
    scoreboard records carry events: [] so this is a no-op for them.
    Each event source is refreshed only from its own records, so ESPN
    summary rows (source 'espn') and manual rows are never touched;
    a re-save deletes then re-inserts the same stable ids, so the
    operation is idempotent and a corrected goal list drops stale rows.
    """
    events = [e for e in (m.get('events') or []) if isinstance(e, dict)]
    events = [e for e in events
              if str(e.get('player') or '').strip()
              and str(e.get('type') or '').strip()]
    if not events:
        return
    match_id = str(m['id'])
    by_source = {}
    for e in events:
        by_source.setdefault(str(e.get('source') or source), []).append(e)
    for ev_source, rows in by_source.items():
        c.execute('DELETE FROM events WHERE match_id=? AND source=?', (match_id, ev_source))
        seen = {}
        for e in rows:
            kind = str(e.get('type') or '').strip().lower().replace(' ', '_')
            sig = (e.get('minute'), kind,
                   str(e.get('team') or '').strip().lower(),
                   str(e.get('player') or '').strip().lower())
            ordinal = seen.get(sig, 0)
            seen[sig] = ordinal + 1
            eid = str(e.get('id') or '') or _record_event_id(match_id, e, ordinal)
            c.execute('INSERT OR REPLACE INTO events(id,match_id,minute,type,detail,team,player,source) VALUES(?,?,?,?,?,?,?,?)',
                      (eid, match_id, e.get('minute'), kind, e.get('detail'),
                       e.get('team'), e.get('player'), ev_source))

def save_match(c,m,source):
 # Throttled invalidation: marking stale at most once per TTL window.
 # Audit cycle 123: the context is no longer cleared to None here —
 # clearing forced the next deep-link request to pay a ~13 s
 # synchronous full-scan rebuild; the stale context is now served
 # at once and rebuilt once in the background (_seo_context), while
 # the throttle still bounds rebuilds to one per TTL window.
 now=time.time()
 if now-SEO_CONTEXT_CACHE.get('invalidated_at',0)>=SEO_CONTEXT_TTL:
  SEO_CONTEXT_CACHE['invalidated_at']=now
 lid='league:'+str(m.get('league','Unknown')).lower().replace(' ','-'); hid='team:'+str(m['home']).lower().replace(' ','-'); aid='team:'+str(m['away']).lower().replace(' ','-')
 c.execute('INSERT OR IGNORE INTO leagues VALUES(?,?,?)',(lid,m.get('league','Unknown'),m.get('country','')))
 c.execute('INSERT OR IGNORE INTO teams(id,name,country) VALUES(?,?,?)',(hid,m['home'],m.get('country',''))); c.execute('INSERT OR IGNORE INTO teams(id,name,country) VALUES(?,?,?)',(aid,m['away'],m.get('country','')))
 c.execute('''INSERT INTO matches VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET league_id=excluded.league_id,home_id=excluded.home_id,away_id=excluded.away_id,kickoff=excluded.kickoff,status=excluded.status,minute=excluded.minute,home_score=excluded.home_score,away_score=excluded.away_score,source=excluded.source,updated_at=excluded.updated_at,payload=excluded.payload''', (str(m['id']),lid,hid,aid,m.get('kickoff'),m.get('status','NS'),m.get('minute'),m.get('home_score'),m.get('away_score'),source,int(time.time()),json.dumps(m,ensure_ascii=False)))
 _persist_record_events(c, m, source)

def _events_table_rows(c, player=None, team=None):
    """Primary events-table rows as event payloads (audit cycle 120).

    The events table is the only store holding OpenLigaDB /
    football-json goal events; the canonical source records hold ESPN
    summaries only. Callers pass the rows as ``extra_events`` to
    build_player_profile / derived_player_profiles so players known
    only from stored events get profiles, search hits and catalog
    entries. Scoped to one player (and team) when given; otherwise
    every row with a player. SQLite lower() is ASCII-only, so a scoped
    query that finds nothing falls back to a Python casefold scan over
    distinct names (accented names such as Fullkrug).
    """
    cols = "id,match_id,minute,type,detail,team,player,source"
    if player is not None:
        rows = c.execute(f"SELECT {cols} FROM events WHERE lower(player)=lower(?)", (player,)).fetchall()
        if not rows:
            wanted = str(player).strip().casefold()
            names = [r[0] for r in c.execute("SELECT DISTINCT player FROM events WHERE player IS NOT NULL")]
            hit = next((n for n in names if str(n or '').strip().casefold() == wanted), None)
            if hit is not None:
                rows = c.execute(f"SELECT {cols} FROM events WHERE player=?", (hit,)).fetchall()
        if team is not None:
            rows = [r for r in rows if str(r['team'] or '').strip().casefold() == str(team).strip().casefold()]
        return [dict(r) for r in rows]
    return [dict(r) for r in c.execute(f"SELECT {cols} FROM events WHERE player IS NOT NULL AND trim(player)<>''")]

def _events_table_player_pairs(c):
    """Distinct (player, team) pairs from the events table."""
    return [(str(r[0] or '').strip(), str(r[1] or '').strip())
            for r in c.execute("SELECT DISTINCT player, team FROM events WHERE player IS NOT NULL AND trim(player)<>''")]

def verify_password(password, encoded_hash=None):
 # Format: pbkdf2_sha256$iterations$salt_hex$digest_hex
 try:
  algo,it,salt,digest=(encoded_hash if encoded_hash is not None else ADMIN_HASH).split('$',3)
  if algo!='pbkdf2_sha256': return False
  actual=hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),int(it)).hex()
  return hmac.compare_digest(actual,digest)
 except Exception:return False
def hash_user_password(password):
 salt=secrets.token_bytes(16); iterations=310_000
 digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,iterations).hex()
 return f"pbkdf2_sha256${iterations}${salt.hex()}${digest}"
def valid_email(value):
 value=str(value or '').strip()
 return len(value)<=254 and value.count('@')==1 and '.' in value.rsplit('@',1)[-1] and not any(ch.isspace() for ch in value)
def user_principal(token):
 value=USER_TOKENS.get(token)
 if not value:return None
 if value.get('expires_at',0)<time.time():USER_TOKENS.pop(token,None);return None
 return value
NOTIFICATION_CATEGORIES=frozenset({'kickoff','full_time','goals','red_cards'})
def poll_results(c,polls,viewer):
 """One query per field for all polls — no per-poll vote queries (N+1)."""
 result=[]
 if not polls:return result
 ids=[row['id'] for row in polls]
 marks=','.join('?' for _ in ids)
 counts={}
 for vote in c.execute('SELECT poll_id,option_index,COUNT(*) n FROM community_votes WHERE poll_id IN ('+marks+') GROUP BY poll_id,option_index',ids):
  counts.setdefault(vote['poll_id'],{})[int(vote['option_index'])]=vote['n']
 mine={}
 if viewer:
  mine={row['poll_id']:row['option_index'] for row in c.execute('SELECT poll_id,option_index FROM community_votes WHERE user_id=? AND poll_id IN ('+marks+')',(viewer['id'],*ids))}
 for poll in polls:
  options=json.loads(poll['options_json']); tallies=counts.get(poll['id'],{})
  numbers=[tallies.get(i,0) for i in range(len(options))]
  result.append({'id':poll['id'],'question':poll['question'],'options':options,'counts':numbers,'total_votes':sum(numbers),'my_vote':mine.get(poll['id']),'username':poll['username'],'team_id':poll['team_id'],'match_id':poll['match_id'],'created_at':poll['created_at']})
 return result
def notify_followers(c,targets,category,title,body,match_id,event_id):
 """One INSERT ... SELECT for all eligible followers (no N+1 reads/writes).

 Favorites join notification preferences in the same statement, served by the
 covering index from migration 004. The generated id is suffixed with the
 user id so one statement creates a distinct row per recipient. ``category``
 comes only from the fixed set above, so it is safe as a column name.
 """
 if category not in NOTIFICATION_CATEGORIES:raise ValueError('invalid notification category')
 pairs=list(targets)
 if not pairs:return 0
 where=' OR '.join('(f.entity_type=? AND f.entity_id=?)' for _ in pairs)
 values=[p for pair in pairs for p in pair]
 sql=("INSERT OR IGNORE INTO notifications(id,user_id,category,title,body,match_id,event_id,created_at) "
      "SELECT ? || '-' || f.user_id,f.user_id,?,?,?,?,?,? FROM favorites f "
      "JOIN notification_preferences np ON np.user_id=f.user_id "
      f"WHERE np.{category}=1 AND ({where})")
 token=secrets.token_urlsafe(16)
 cur=c.execute(sql,(token,category,title,body,str(match_id),str(event_id),int(time.time()),*values))
 return cur.rowcount
def create_status_notifications(c,match,previous_status):
 current=str(match.get('status','')).upper();previous=str(previous_status or '').upper()
 if current in {'1H','2H','HT','ET','BT','P'} and previous in {'NS','TBD',''}:category='kickoff';title='Kick-off'
 elif current in {'FT','AET','PEN'} and previous not in {'FT','AET','PEN'}:category='full_time';title='Full time'
 else:return 0
 lid='league:'+str(match.get('league','Unknown')).lower().replace(' ','-')
 targets={('team','team:'+str(match.get('home','')).lower().replace(' ','-')),('team','team:'+str(match.get('away','')).lower().replace(' ','-')),('league',lid)}
 return notify_followers(c,targets,category,title,f"{match.get('home')} vs {match.get('away')}",match.get('id'),f"status:{match.get('id')}:{current}")
def create_fan_notifications(c,event):
 kind=str(event.get('type','')).lower().replace(' ','_')
 if kind in {'goal','penalty_goal','own_goal'}:category='goals'
 elif kind in {'red_card','redcard','second_yellow_red'}:category='red_cards'
 else:return 0
 match=c.execute('SELECT id,league_id,home_id,away_id,home_score,away_score FROM matches WHERE id=?',(str(event.get('match_id')),)).fetchone()
 if not match:return 0
 targets={('team',match['home_id']),('team',match['away_id']),('league',match['league_id'])}
 team=str(event.get('team') or 'A team');player=str(event.get('player') or 'Unknown player');minute=event.get('minute')
 title=('Goal' if category=='goals' else 'Red card')+' · '+team
 body=player+(f" · {minute}′" if minute is not None else '')
 return notify_followers(c,targets,category,title,body,match['id'],str(event.get('id')))
def build_match_center(fixture: dict, events: list[dict], details: list[dict]) -> dict:
 """Assemble a source-aware match centre from locally stored records only."""
 lineups=[]; statistics=[]; provider_events=[]
 for item in details:
  payload=item.get('payload') or {}
  kind=item.get('entity_type')
  if kind=='lineup': lineups.append({**payload,'source':item.get('source'),'last_seen_at':item.get('last_seen_at')})
  elif kind=='statistics': statistics.append({**payload,'source':item.get('source'),'last_seen_at':item.get('last_seen_at')})
  elif kind=='event': provider_events.append({**payload,'source':item.get('source')})
 timeline=list(events)+provider_events
 # Keep source records distinct; identical IDs from different providers are not silently merged.
 timeline.sort(key=lambda e:(e.get('minute') is None, e.get('minute') if e.get('minute') is not None else 10**6, str(e.get('id',''))))
 shots=[]
 for event in timeline:
  x=event.get('x',event.get('coordinates',{}).get('x') if isinstance(event.get('coordinates'),dict) else None)
  y=event.get('y',event.get('coordinates',{}).get('y') if isinstance(event.get('coordinates'),dict) else None)
  kind=str(event.get('type','')).lower()
  if ('shot' in kind or 'goal' in kind) and x is not None and y is not None:
   shots.append({'x':x,'y':y,'outcome':event.get('detail') or kind,'team':event.get('team'),'player':event.get('player'),'minute':event.get('minute'),'source':event.get('source')})
 player_ratings=[]
 for item in statistics:
  for row in item.get('player_ratings',[]) if isinstance(item.get('player_ratings'),list) else []:
   if isinstance(row,dict): player_ratings.append({**row,'source':item.get('source')})
 return {'fixture':fixture,'timeline':timeline,'lineups':lineups,'statistics':statistics,
         'shot_map':shots,'player_ratings':player_ratings,
         'availability':{'events':bool(timeline),'lineups':bool(lineups),'statistics':bool(statistics),
                         'shot_map':bool(shots),'player_ratings':bool(player_ratings)},
         'note':'Only imported records are shown. Missing lineups, statistics, coordinates or ratings are not inferred.'}

def build_match_center(fixture: dict, events: list[dict], details: list[dict]) -> dict:
 """Assemble a source-aware match centre from locally stored records only."""
 lineups=[]; statistics=[]; provider_events=[]
 for item in details:
  payload=item.get('payload') or {}; kind=item.get('entity_type')
  if kind=='lineup': lineups.append({**payload,'source':item.get('source'),'last_seen_at':item.get('last_seen_at')})
  elif kind=='statistics': statistics.append({**payload,'source':item.get('source'),'last_seen_at':item.get('last_seen_at')})
  elif kind=='event': provider_events.append({**payload,'source':item.get('source')})
 timeline=list(events)+provider_events
 timeline.sort(key=lambda e:(e.get('minute') is None,e.get('minute') if e.get('minute') is not None else 10**6,str(e.get('id',''))))
 shots=[]
 for event in timeline:
  coords=event.get('coordinates') if isinstance(event.get('coordinates'),dict) else {}
  x=event.get('x',coords.get('x')); y=event.get('y',coords.get('y'))
  kind=str(event.get('type','')).lower()
  if ('shot' in kind or 'goal' in kind) and x is not None and y is not None:
   shots.append({'x':x,'y':y,'outcome':event.get('detail') or kind,'team':event.get('team'),'player':event.get('player'),'minute':event.get('minute'),'source':event.get('source')})
 ratings=[]
 for item in statistics:
  values=item.get('player_ratings',[])
  if isinstance(values,list):
   ratings.extend([{**r,'source':item.get('source')} for r in values if isinstance(r,dict)])
 return {'fixture':fixture,'timeline':timeline,'lineups':lineups,'statistics':statistics,'shot_map':shots,'player_ratings':ratings,
         'availability':{'events':bool(timeline),'lineups':bool(lineups),'statistics':bool(statistics),'shot_map':bool(shots),'player_ratings':bool(ratings)},
         'note':'Only imported records are shown. Missing lineups, statistics, coordinates or ratings are not inferred.'}

def espn_centre(fixture: dict, centre: dict, local_events: list[dict], details: list[dict]) -> dict:
 """Overlay live ESPN summary data onto a stored match centre (Iteration 49).

 Events, team statistics and lineups from the ESPN summary endpoint are
 merged through build_match_center with source 'espn'; venue/attendance
 are attached when ESPN actually supplied them. On any provider failure
 the stored centre is returned unchanged, with the enrichment block
 honestly reporting the failure instead of inventing data.
 """
 match_id=str(fixture.get('id'))
 slug=fixture.get('espn_slug') or espn_provider.resolve_league(fixture.get('league'))
 if not slug:return centre
 event_id=match_id[len('espn-'):]
 # Phase 2: the summary fetch goes through the engine — retry with
 # backoff, provider health, and policy TTLs (120 s live, 24 h for
 # finished matches whose summaries never change) instead of a live
 # fetch on the old flat 30 s cache.
 try:
  parsed=ENGINE.summary(slug,event_id,finished=str(fixture.get('status') or '') in ('FT','AET','PEN'))
 except Exception as e:
  print('ESPN summary error:',e)
  centre['enrichment']={'source':'espn','available':False,'error':type(e).__name__}
  return centre
 overlay=[]
 for event in parsed.get('events') or []:overlay.append({'entity_type':'event','source':'espn','payload':event})
 for lineup in parsed.get('lineups') or []:overlay.append({'entity_type':'lineup','source':'espn','payload':lineup,'last_seen_at':int(time.time())})
 for stats in parsed.get('statistics') or []:overlay.append({'entity_type':'statistics','source':'espn','payload':stats,'last_seen_at':int(time.time())})
 if overlay:
  # Phase 2 persists ESPN summaries into the store; when the live overlay
  # is available it supersedes the stored espn copies (same facts, fresher)
  # so the centre never shows an event or lineup twice.
  stored=[d for d in details if d.get('source')!='espn']
  local=[e for e in local_events if e.get('source')!='espn']
  centre=build_match_center(fixture,local,stored+overlay)
  centre['note']='Stored records plus live ESPN summary data: timeline events, team statistics and lineups exactly as supplied by ESPN. Shot coordinates and player ratings are not provided by ESPN and are not inferred.'
 centre['enrichment']={'source':'espn','available':bool(overlay),
                       'events':len(parsed.get('events') or []),
                       'statistics':len(parsed.get('statistics') or []),
                       'lineups':len(parsed.get('lineups') or [])}
 if parsed.get('venue'):centre['venue']=parsed['venue']
 if parsed.get('attendance') is not None:centre['attendance']=parsed['attendance']
 return centre

class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'apps'/'web'),**kw)
 def send_head(self):
  """Cheap conditional GETs for immutable/versioned static assets."""
  self._static_etag=None; self._etag_sent=False
  path=urllib.parse.urlparse(self.path).path
  if cache_policy.is_cacheable_static(path):
   try:
    target=Path(self.translate_path(path))
    if target.is_file():
     etag=cache_policy.file_etag(target)
     self._static_etag=etag
     if self.headers.get('If-None-Match')==etag:
      self._etag_sent=True
      self.send_response(304)
      self.send_header('ETag',etag)
      for name,value in cache_policy.static_headers(path).items(): self.send_header(name,value)
      self.end_headers()
      return None
   except OSError:
    pass
  return super().send_head()
 def end_headers(self):
  # Phase 8: the two embeddable widget pages are the ONLY responses allowed
  # to be framed (third-party sites embed them in iframes). They carry no
  # session UI and no credentials; every other path keeps X-Frame DENY.
  widget_path=urllib.parse.urlparse(self.path).path.startswith('/widget/')
  self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
  if widget_path: self.send_header('Content-Security-Policy','frame-ancestors *')
  else: self.send_header('X-Frame-Options','DENY')
  self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
  if getattr(self,'_static_etag',None) and not getattr(self,'_etag_sent',False): self.send_header('ETag',self._static_etag)
  # Phase 4: cache policy is centralized. send_json already stamped API
  # responses; only static assets still need browser/CDN lifetimes here.
  try:
   _hdrs=b''.join(self._headers_buffer).decode('latin-1') if getattr(self,'_headers_buffer',None) else ''
   if 'cache-control' not in _hdrs.lower():
    _status_ok=False
    for _chunk in (self._headers_buffer or []):
     if _chunk.startswith(b'HTTP/'):
      _status_ok=b' 200 ' in _chunk; break
    if _status_ok and self.command in ('GET','HEAD'):
     _p=urllib.parse.urlparse(self.path).path
     if cache_policy.is_cacheable_static(_p):
      for _name,_value in cache_policy.static_headers(_p).items():
       if _name.lower() not in _hdrs.lower(): self.send_header(_name,_value)
  except Exception:
   pass
  super().end_headers()
 def send_json(self,obj,status=200,cached=False):
  global HTTP_REQUESTS, HTTP_ERRORS
  with METRICS_LOCK:
   HTTP_REQUESTS+=1
   if status>=500: HTTP_ERRORS+=1
  cache_path=getattr(self,'_cache_lookup_path',urllib.parse.urlparse(self.path).path)
  cache_query=getattr(self,'_cache_lookup_query',urllib.parse.urlparse(self.path).query)
  may_cache=(not cached and status==200
             and cache_policy.is_cacheable_api_get(cache_path,self.command)
             and not self.headers.get('Authorization')
             and 'no-cache' not in self.headers.get('Cache-Control','').lower())
  if cached:
   headers=cache_policy.headers_for(cache_path,status,self.command); headers['X-Cache']='HIT'
  elif may_cache:
   headers=cache_policy.headers_for(cache_path,status,self.command); headers['X-Cache']='MISS'
  else:
   headers={'Cache-Control':'no-store'}
  b=json.dumps(obj,ensure_ascii=False).encode()
  self.send_response(status)
  self.send_header('Content-Type','application/json; charset=utf-8')
  self.send_header('Content-Length',str(len(b)))
  for name,value in headers.items(): self.send_header(name,value)
  self.end_headers()
  self.wfile.write(b)
  if may_cache:
   try: RESPONSE_CACHE.set(cache_policy.normalize_key(self.command,cache_path,cache_query),obj,status)
   except Exception: pass
 def body(self):
  forwarded=getattr(self,'_v1_body',None)
  if forwarded is not None:return forwarded
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n>65536: raise ValueError('request too large')
   return json.loads(self.rfile.read(n) or b'{}')
  except Exception: raise ValueError('invalid JSON body')
 def send_text(self,text,content_type,status=200,cache_control=None):
  b=text.encode('utf-8'); self.send_response(status); self.send_header('Content-Type',content_type); self.send_header('Content-Length',str(len(b)))
  if cache_control: self.send_header('Cache-Control',cache_control)
  self.end_headers(); self.wfile.write(b)
 def request_base(self):
  return public_base_url(self.headers.get('Host'),self.headers.get('X-Forwarded-Proto'))
 def serve_index(self):
  """Serve the SPA shell (Iteration 50): canonical/OG placeholder URLs are
  rewritten to the resolved public base, and the analytics beacon is
  injected ONLY when ANALYTICS_ENDPOINT is configured. With the env unset
  the served shell contains no tracking snippet at all.

  Phase 6: the rendered shell is cached per (public base, analytics
  endpoint, monetization flags, file mtime) — the transforms above are
  pure functions of those inputs, so re-reading and re-rendering the
  file on every request was wasted work on the free tier's CPU."""
  shell_path=ROOT/'apps'/'web'/'index.html'
  try:mtime=shell_path.stat().st_mtime_ns
  except OSError:mtime=0
  base=self.request_base(); endpoint=analytics_endpoint()
  key=(base,endpoint,monetization.ads_enabled(),monetization.premium_enabled(),mtime)
  raw=_INDEX_SHELL_CACHE.get(key)
  if raw is None:
   raw=shell_path.read_bytes().decode('utf-8')
   if base and base!=SEO_PLACEHOLDER_BASE:
    raw=raw.replace(SEO_PLACEHOLDER_BASE,base)
   if endpoint:
    snippet=ANALYTICS_SNIPPET.replace('__ANALYTICS_ENDPOINT__',json.dumps(endpoint))
    raw=raw.replace('</body>',snippet+'</body>') if '</body>' in raw else raw+snippet
   raw=self.inject_monetization(raw)
   _INDEX_SHELL_CACHE.clear(); _INDEX_SHELL_CACHE[key]=raw
  return self.send_text(raw,'text/html; charset=utf-8',cache_control='no-cache')
 def inject_monetization(self,raw):
  """Phase 9: ONLY when the monetization test machinery is enabled,
  inject the studied ad slots (between match sections, below the
  match centre, in the news section), the fan-workspace premium panel
  and the monetization client script. With flags off — the default —
  the shell is served byte-identical: zero public trace, zero layout
  shift. In test mode slots carry a clearly-labelled house placeholder
  and no third-party ad script exists anywhere in this phase."""
  if monetization.ads_enabled():
   label=('مساحة إعلانية — وضع الاختبار (لا إعلانات حقيقية)'
          if monetization.monetization_mode()=='test' else 'مساحة إعلانية')
   def slot(name):
    return (f'<div class="ad-slot" data-ad-slot="{name}" role="complementary" aria-label="Advertisement">'
            f'<span class="ad-slot-tag">إعلان</span><span class="ad-slot-label">{label}</span></div>')
   raw=raw.replace('<div id="match-analytics" class="match-detail" aria-live="polite" hidden></div>',
                   '<div id="match-analytics" class="match-detail" aria-live="polite" hidden></div>'+slot('match-centre'),1)
   raw=raw.replace('</section><section id="calendar"','</section>'+slot('match-list')+'<section id="calendar"',1)
   raw=raw.replace('<div id="news-list" class="news-list"></div>',
                   '<div id="news-list" class="news-list"></div>'+slot('news'),1)
  if monetization.premium_enabled():
   panel=('<div id="premium-panel" class="premium-panel" hidden>'
          '<h3>KOOORA PRO Premium — وضع الاختبار</h3>'
          '<p id="premium-status" role="status">جارٍ التحقق من حالة الاشتراك…</p>'
          '<p class="fan-note" id="premium-price"></p>'
          '<button id="premium-subscribe" type="button">الاشتراك عبر بوابة الاختبار</button>'
          '<button id="premium-cancel" type="button" hidden>إلغاء الاشتراك</button>'
          '<p class="fan-note">الدفع محاكى بالكامل ببطاقات اختبار — لا تُخصم أي مبالغ حقيقية ولا توجد إيرادات.</p></div>')
   raw=raw.replace('<div id="fan-workspace" hidden>','<div id="fan-workspace" hidden>'+panel,1)
  if monetization.ads_enabled() or monetization.premium_enabled():
   script='<script src="/monetization.js"></script>'
   raw=raw.replace('</body>',script+'</body>') if '</body>' in raw else raw+script
  return raw
 def viewer_premium(self):
  """(fan principal, is_premium) for the request's fan token, if any.
  Used by the Phase 9 premium gates; anonymous viewers are non-premium."""
  token=self.user_token()
  principal=user_principal(token) if token else None
  if not principal:return None,False
  with connect() as c:return principal,monetization.is_premium(c,principal['id'])
 def robots_body(self):
  base=self.request_base()
  lines=['User-agent: *','Allow: /',
         'Disallow: /api/admin/','Disallow: /api/auth/','Disallow: /api/account/',
         'Disallow: /metrics','',
         'Sitemap: '+((base+'/sitemap.xml') if base else '/sitemap.xml')]
  return '\n'.join(lines)+'\n'
 def _seo_groups(self):
  """Phase 7 sitemap groups, assembled from stored data by
  services.api.seo_pages and cached as one object (the Iteration-50 shell
  entries are preserved inside the 'main' child)."""
  cached=APP_CACHE.get('seo:groups')
  if isinstance(cached,dict) and 'main' in cached: return cached
  with connect() as c:
   legacy={'league_ids':[str(r['id']) for r in c.execute('SELECT id FROM leagues ORDER BY name')],
           'team_ids':[str(r['id']) for r in c.execute('SELECT id FROM teams ORDER BY name LIMIT 500')],
           'match_rows':[dict(r) for r in c.execute('SELECT id,updated_at FROM matches ORDER BY kickoff DESC LIMIT 500')]}
   groups=seo_pages.collect_sitemap_groups(c,CanonicalStore(CANONICAL_DB),legacy)
  APP_CACHE.set('seo:groups',groups,SEO_SITEMAP_TTL)
  return groups
 def sitemap_xml(self):
  """Phase 7: /sitemap.xml is now a sitemap INDEX. Children:
  /sitemap-main.xml (home + sections + the Iteration-50 shell links),
  /sitemap-matches.xml, /sitemap-teams.xml, /sitemap-players.xml and
  /sitemap-leagues.xml — real deep-link pages only, threshold-filtered
  by services.api.seo_pages. Cached per resolved base like before."""
  base=self.request_base()
  cache_key='seo:sitemap-index:'+(base or 'relative')
  cached=APP_CACHE.get(cache_key)
  if isinstance(cached,str): return cached
  xml=seo_pages.render_sitemap_index(base,self._seo_groups())
  APP_CACHE.set(cache_key,xml,SEO_SITEMAP_TTL)
  return xml
 def sitemap_child_xml(self,kind):
  base=self.request_base()
  cache_key='seo:sitemap:'+kind+':'+(base or 'relative')
  cached=APP_CACHE.get(cache_key)
  if isinstance(cached,str): return cached
  xml=seo_pages.render_urlset(base,self._seo_groups().get(kind) or [])
  APP_CACHE.set(cache_key,xml,SEO_SITEMAP_TTL)
  return xml
 def _seo_context(self):
  """Stored-data context shared by the Phase 7 deep-link pages.

  Phase 11 audit fix: this context (all stored matches + team/league
  directories + the full player index) was rebuilt from the stores on
  EVERY page request (~140 ms CPU per page, multiplying under load).
  It is now cached for SEO_CONTEXT_TTL seconds — rebuilt under LOCK on
  expiry, and invalidated by save_match() at most once per TTL window
  (throttled: the old per-write clear defeated the cache outright and
  rebuilt a full-table scan on every deep-link render — Neon quota
  diagnosis, audit cycle 17, 2026-11-30).

  Audit cycle 123: stale-while-revalidate, same bounds. A stale
  context is served at once and rebuilt once in the background
  (_spawn_seo_refresh), so the first deep-link hit after expiry no
  longer pays the full-scan rebuild on the request path (~13 s live,
  cycle 121 measurement). Only a cold cache (no data at all, e.g.
  boot) still rebuilds synchronously. Rebuild frequency is unchanged
  — at most one per TTL window — and pages stay at most
  SEO_CONTEXT_TTL stale, as before."""
  cached=SEO_CONTEXT_CACHE['data']
  if cached is not None:
   fresh=(time.time()-SEO_CONTEXT_CACHE['at']<SEO_CONTEXT_TTL
          and SEO_CONTEXT_CACHE['at']>=SEO_CONTEXT_CACHE.get('invalidated_at',0.0))
   if not fresh:_spawn_seo_refresh()
   matches,matches_by_id,teams,leagues,players=cached
   return matches,matches_by_id,teams,leagues,players,CanonicalStore(CANONICAL_DB)
  return _rebuild_seo_context()
 def serve_match_page(self,match_id):
  base=self.request_base()
  matches,matches_by_id,teams,leagues,players,store=self._seo_context()
  match=matches_by_id.get(match_id)
  if not match:
   return self.send_text(seo_pages.render_not_found(base,'مباراة'),'text/html; charset=utf-8',status=404)
  with connect() as c:
   events=[dict(r) for r in c.execute('SELECT id,minute,type,detail,team,player,source FROM events WHERE match_id=? ORDER BY minute,id',(match_id,))]
  details=store.list_match_details(match_id,1000)
  lineups=[d['payload'] for d in details if d.get('entity_type')=='lineup']
  statistics=[d['payload'] for d in details if d.get('entity_type')=='statistics']
  ratings=[]
  if match_id.startswith('espn-'):
   # Neon quota fix: match_ratings() re-scans ALL persisted lineups and
   # events per call; cache the per-match result for INTELLIGENCE_TTL.
   # Key differs from the /api/ratings/match endpoint cache, which
   # stores the full payload dict, not the bare ratings list.
   _srk='int:seo-ratings-match:'+match_id
   ratings=APP_CACHE.get(_srk)
   if ratings is None:
    ratings=ratings_module.match_ratings(store,{match_id:match},match_id)
    APP_CACHE.set(_srk,ratings,INTELLIGENCE_TTL)
  match=_enrich_match_venue(match)
  body,noindex=seo_pages.render_match_page(base,match,events,lineups,statistics,ratings,players)
  return self.send_text(body,'text/html; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
 def serve_team_page(self,slug):
  base=self.request_base()
  matches,matches_by_id,teams,leagues,players,store=self._seo_context()
  team=teams.get(slug)
  if not team:
   # Short-form slug ('roma' for 'AS Roma', 'dortmund' for 'Borussia
   # Dortmund'): the directory is keyed by canonical slug, so resolve
   # through the hub's alias-aware find_team and map the resolved row
   # back to its directory slot (audit cycle 103). No alias entries
   # are added to the directory itself, so the sitemap stays
   # de-duplicated; the served page carries the canonical slug.
   resolved=team_hub_module.find_team(connect,slug)
   if resolved:
    team=teams.get(seo_pages.team_slug(resolved['id']))
    if not team:
     # Alias slug ('stade-rennais'): the row exists but its slot was
     # unified into the canonical spelling's slot ('rennes') by the
     # cycle-159 directory unification, so remap by canonical team
     # key instead of 404ing; the served page carries the canonical
     # slug, as with the short forms above.
     team=seo_pages.canonical_team_slot(teams,resolved['name'])
  if not team:
   return self.send_text(seo_pages.render_not_found(base,'فريق'),'text/html; charset=utf-8',status=404)
  body,noindex=seo_pages.render_team_page(base,team,players)
  return self.send_text(body,'text/html; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
 def serve_league_page(self,slug):
  base=self.request_base()
  matches,matches_by_id,teams,leagues,players,store=self._seo_context()
  league=leagues.get(slug)
  if not league:
   alias=seo_pages.LEAGUE_SLUG_ALIASES.get(slug)
   if alias:league=leagues.get(alias)
  if not league:
   return self.send_text(seo_pages.render_not_found(base,'بطولة'),'text/html; charset=utf-8',status=404)
  table=None; table_source=''
  slug_espn=league.get('espn_slug')
  if espn_enabled() and slug_espn:
   try:
    rows=ENGINE.standings(slug_espn)['items']
    if rows: table=rows; table_source='جدول الترتيب من ESPN (نفس مصدر بيانات المنصة).'
   except Exception as e:
    print('ESPN standings error:',e)
  if table is None:
   table=seo_pages.compute_table(league['matches'])
   table_source='جدول محسوب من النتائج النهائية المخزّنة في المنصة فقط (نافذة المزامنة) — ليس بالضرورة الجدول الموسمي الكامل.'
  scorers=[]
  league_match_ids=[str(m.get('id')) for m in league['matches']]
  if league_match_ids:
   placeholders=','.join('?'*len(league_match_ids))
   with connect() as c:
    scorers=[dict(r) for r in c.execute("SELECT player,team,COUNT(*) AS goals FROM events WHERE player IS NOT NULL AND trim(player)<>'' AND lower(type) IN ('goal','penalty_goal') AND match_id IN ("+placeholders+") GROUP BY player,team ORDER BY goals DESC,player LIMIT 10",league_match_ids)]
  body,noindex=seo_pages.render_league_page(base,league,table,table_source,scorers,players)
  return self.send_text(body,'text/html; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
 def serve_player_page(self,player_id):
  base=self.request_base()
  matches,matches_by_id,teams,leagues,players,store=self._seo_context()
  slot=players.get(player_id)
  if not slot:
   return self.send_text(seo_pages.render_not_found(base,'لاعب'),'text/html; charset=utf-8',status=404)
  # Audit cycle 121: an events-only scorer's profile comes from the
  # stored goal events — without them build_player_profile returns
  # None and the page 404s even with a slot.
  with connect() as _c:
   extra=_events_table_rows(_c,player=slot['name'],team=slot['team'])
  profile=player_data_module.build_player_profile(store,matches_by_id,slot['name'],slot['team'],extra_events=extra)
  if profile is None:
   return self.send_text(seo_pages.render_not_found(base,'لاعب'),'text/html; charset=utf-8',status=404)
  rated=[]
  for item in profile['history']:
   if not item.get('played'): continue
   for entry in ratings_module.match_ratings(store,matches_by_id,item['match_id']):
    if entry['player'].casefold()==slot['name'].casefold():
     item['rating']=entry['rating']; rated.append(entry['rating']); break
  if rated: profile['totals']['average_rating']=round(sum(rated)/len(rated),2)
  body,noindex=seo_pages.render_player_page(base,profile,slot)
  return self.send_text(body,'text/html; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
 def _newsroom_matches(self):
  """Stored match payloads by id — the newsroom works on stored data
  only, never on a live provider call."""
  with connect() as c:
   matches=seo_pages.load_matches(c)
  return {str(m.get('id')):m for m in matches}
 def serve_report_page(self,report_id):
  """Phase 10: a published newsroom report as an indexable article
  page. Drafts and archived reports 404 exactly like unknown ids —
  unpublished text is never publicly reachable."""
  base=self.request_base()
  with connect() as c:
   report=newsroom.get_report(c,report_id)
   if not report or report['status']!='published':
    return self.send_text(seo_pages.render_not_found(base,'تقرير'),'text/html; charset=utf-8',status=404)
   row=c.execute('SELECT payload FROM matches WHERE id=?',(report['match_id'],)).fetchone()
  match=None
  if row:
   try:match=json.loads(row['payload'])
   except (TypeError,ValueError):match=None
  body,noindex=seo_pages.render_report_page(base,report,match)
  return self.send_text(body,'text/html; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
 def serve_widget_today(self):
  """Phase 8 embeddable widget: today's matches from the stored
  catalogue (nearest match day, honestly labelled, when today is
  empty). Framing is allowed for this path only — see end_headers."""
  base=self.request_base()
  with connect() as c:
   matches=seo_pages.load_matches(c)
  today=time.strftime('%Y-%m-%d',time.gmtime())
  rows,date_str,is_today=widgets_module.pick_widget_day(matches,today)
  body=widgets_module.render_today_widget(rows,date_str,is_today,base)
  return self.send_text(body,'text/html; charset=utf-8',cache_control='public, max-age=60')
 def _search_collect(self,items,term,kind,limit):
  """The three /api/search sources for one (already Latin) term.

  Daily audit cycle 111: extracted verbatim from the /api/search
  handler so an Arabic query can run the same sources once per Latin
  expansion of its Arabic display name. Stored matches first, then the
  canonical directory, then the catalogue fallback only for kinds the
  canonical store returned nothing for (degraded store, e.g. the Neon
  quota freeze). Real stored data only, never invented.
  """
  needle=fold_accents(term); results=[]
  if kind in {'all','match'}:
   for m in items:
    home=str(m.get('home','')); away=str(m.get('away','')); league_name=str(m.get('league',''))
    if search_match(' '.join((home,away,league_name)),term):
     results.append({'type':'match','id':m.get('id'),'home':home,'away':away,'league':league_name,'kickoff':m.get('kickoff'),'status':m.get('status'),'demo':bool(m.get('demo',False))})
  if kind in {'all','player','team','league'}:
   canonical_counts={}
   try:
    # NOTE (audit cycle 21, 2026-11-30): GlobalDataHub and CanonicalStore
    # are imported ONCE at module level (server.py:13-14). A function-level
    # re-import inside do_GET/do_POST makes the name a method local for
    # the WHOLE method, so any other branch using it first raises
    # UnboundLocalError and the request dies with an empty 502 -- that
    # is exactly what the cycle-18 search fallback did to CanonicalStore
    # (top-assists, profiles, season ratings, TOTW, match centre all
    # 502 while search itself kept working). Never re-import a
    # module-level name inside a handler; use the module import.
    hub=GlobalDataHub(CANONICAL_DB)
    for entity_kind in (['player','team','league'] if kind=='all' else [kind]):
     found=hub.search(entity_kind,term,limit=limit).get('items',[])
     canonical_counts[entity_kind]=len(found)
     results.extend({'type':entity_kind,'id':x.get('id'),'name':x.get('display_name'),
                     'country':(x.get('attributes') or {}).get('country','')} for x in found)
   except Exception as exc:
    print('Canonical search unavailable:',type(exc).__name__)
   # Fallback (daily audit 2026-11-30): when canonical holds nothing for
   # a kind -- degraded store, e.g. the Neon quota freeze -- supplement
   # from the stored match catalogue (teams/leagues tables) and, for
   # players, from profiles derived from stored lineups. Real stored
   # data only, never invented; canonical stays primary, so this runs
   # only when it returned zero for that kind.
   for entity_kind in (['player','team','league'] if kind=='all' else [kind]):
    # Players always merge the derived list (audit defect
    # 2026-12-11): canonical holding *some* Salahs suppressed the
    # fallback entirely, so Mohamed Salah -- present in stored
    # lineups -- never appeared. Derived rows dedupe against
    # canonical names below; team/league keep zero-only fallback.
    if entity_kind!='player' and canonical_counts.get(entity_kind,0)>0:continue
    try:
     if entity_kind in {'team','league'}:
      table='teams' if entity_kind=='team' else 'leagues'
      with connect() as c:rows=[dict(r) for r in c.execute('SELECT id,name,country FROM '+table+' WHERE name LIKE ? ORDER BY name LIMIT ?',('%'+term+'%',limit))]
      if not rows:
       # Accent-insensitive fallback (cycle 81): SQL LIKE cannot fold
       # accents, so scan the small catalogue table in Python.
       folded=fold_accents(term)
       with connect() as c:catalog=[dict(r) for r in c.execute('SELECT id,name,country FROM '+table+' ORDER BY name')]
       rows=[r for r in catalog if folded in fold_accents(r['name'])][:limit]
      seen={str(x.get('id')) for x in results if x.get('type')==entity_kind}
      results.extend({'type':entity_kind,'id':r['id'],'name':r['name'],'country':r.get('country','')} for r in rows if str(r['id']) not in seen)
     elif entity_kind=='player':
      from services.api.derived_players import derived_player_id, derived_player_profiles
      # Audit cycle 130: a cold player search re-derived ALL player
      # profiles from the stored lineups on every call (a full Python
      # scan of every persisted summary -- ~5 s live -- and once per
      # Latin expansion of an Arabic query, ~10 s). The derivation
      # changes only when new summaries are saved, so cache the full
      # list for INTELLIGENCE_TTL (300 s, the established TTL for
      # derived intelligence data); each call still filters its own
      # copy, so the cached list is never mutated. The cache key
      # carries the (count, max last_seen_at) fingerprint of the espn
      # lineup/event records the derivation reads, so a new or
      # refreshed record -- from this process or a sync worker in
      # another one -- invalidates it at once instead of waiting out
      # the TTL. Search results are not a live-scores surface, so a
      # few minutes of staleness is acceptable -- the 30 s response
      # cache already permits it.
      _store = CanonicalStore(CANONICAL_DB)
      _fingerprint = _store.source_records_fingerprint("espn", ("lineup", "event"))
      _derived_key = "search:derived-players:%d:%d" % _fingerprint
      _all_derived = APP_CACHE.get(_derived_key)
      if _all_derived is None:
       _all_derived = derived_player_profiles(_store)
       APP_CACHE.set(_derived_key, _all_derived, INTELLIGENCE_TTL)
      derived = [p for p in _all_derived if search_match(p['player'],term)]
      # Audit cycle 120: players known only from stored goal events
      # (OpenLigaDB / football-json scorers) have no ESPN records, so
      # the derivation above misses them and search could not find the
      # leaderboard's own top scorer. The events table is the fallback
      # source, keyed by the same derived id the catalog resolves, so
      # search -> catalog round-trips.
      with connect() as _c: _pairs=_events_table_player_pairs(_c)
      _seen={p['player_id'] for p in derived}
      for _name,_team in _pairs:
       if not _name or not search_match(_name,term): continue
       _pid=derived_player_id(_name,_team)
       if _pid in _seen: continue
       _seen.add(_pid)
       derived.append({'player_id':_pid,'player':_name})
      # Dedupe against canonical players already in results: the
      # same person must not appear twice under two ids.
      _known_names={fold_search(str(x.get('name') or '')) for x in results if x.get('type')=='player'}
      _known_ids={str(x.get('id')) for x in results if x.get('type')=='player'}
      derived=[p for p in derived if str(p['player_id']) not in _known_ids
               and fold_search(p['player']) not in _known_names]
      results.extend({'type':'player','id':p['player_id'],'name':p['player'],'country':''} for p in derived[:limit])
    except Exception as exc:
     print('Search catalogue fallback unavailable:',type(exc).__name__)
  return results
 def do_GET(self):
  p=urllib.parse.urlparse(self.path); q=urllib.parse.parse_qs(p.query)
  self._cache_lookup_path=p.path; self._cache_lookup_query=p.query
  self._static_etag=None; self._etag_sent=False
  if cache_policy.is_cacheable_api_get(p.path,self.command) and not self.headers.get('Authorization') and 'no-cache' not in self.headers.get('Cache-Control','').lower():
   hit=RESPONSE_CACHE.get(cache_policy.normalize_key(self.command,p.path,p.query))
   if hit: return self.send_json(hit.get('payload'),hit.get('status',200),cached=True)
  if p.path.startswith('/api/v1/') and not getattr(self,'_v1_compat',False):
   return dispatch_versioned(self,'GET',p,q,None)
  if self.enforce_admin_auth(p.path):return
  if p.path=='/api/health/ping':
   # Iteration 53: featherweight liveness for keep-alive pingers and
   # platform health checks — answers from memory, no DB/provider work.
   return self.send_json({'ok':True,'service':'kooora-pro','ts':int(time.time())})
  if p.path=='/robots.txt':
   return self.send_text(self.robots_body(),'text/plain; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
  if p.path=='/sitemap.xml':
   return self.send_text(self.sitemap_xml(),'application/xml; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
  if p.path in ('/sitemap-main.xml','/sitemap-matches.xml','/sitemap-teams.xml','/sitemap-players.xml','/sitemap-leagues.xml'):
   kind=p.path[len('/sitemap-'):-len('.xml')]
   return self.send_text(self.sitemap_child_xml(kind),'application/xml; charset=utf-8',cache_control=f'public, max-age={SEO_TTL}')
  if p.path.startswith('/report/'):
   ident=urllib.parse.unquote(p.path[len('/report/'):])
   if ident and '/' not in ident:return self.serve_report_page(ident)
  if p.path.startswith(('/match/','/team/','/player/','/league/')):
   parts=p.path.strip('/').split('/')
   if len(parts)==2:
    kind,ident=parts[0],urllib.parse.unquote(parts[1])
    if kind=='match': return self.serve_match_page(ident)
    if kind=='team': return self.serve_team_page(ident)
    if kind=='player': return self.serve_player_page(ident)
    if kind=='league': return self.serve_league_page(ident)
  if p.path=='/widget/today':
   return self.serve_widget_today()
  if p.path=='/widget/favorites':
   return self.send_text(widgets_module.render_favorites_widget(self.request_base()),'text/html; charset=utf-8',cache_control='no-cache')
  if p.path=='/monetization.js':
   # Phase 9 client: served only while the test machinery is enabled;
   # with flags off the file might as well not exist.
   if not (monetization.ads_enabled() or monetization.premium_enabled()):
    return self.send_json({'error':'not found'},404)
   return self.send_text((ROOT/'apps'/'web'/'monetization.js').read_text(encoding='utf-8'),'text/javascript; charset=utf-8',cache_control='no-cache')
  if p.path.startswith('/pay/test/'):
   # Simulated hosted checkout page of the Phase 9 test provider.
   token=urllib.parse.unquote(p.path[len('/pay/test/'):])
   if '/' in token or monetization.monetization_mode()!='test' or not monetization.premium_enabled():
    return self.send_text('Not found','text/plain; charset=utf-8',status=404)
   with connect() as c:sub=monetization.find_checkout(c,token)
   if not sub:return self.send_text('Checkout session not found','text/plain; charset=utf-8',status=404)
   if sub['status']!='pending':return self.send_text('This checkout session is no longer pending.','text/plain; charset=utf-8',status=409)
   return self.send_text(monetization.render_test_checkout(sub),'text/html; charset=utf-8',cache_control='no-store')
  if p.path in ('/','/index.html'):
   return self.serve_index()
  if p.path=='/metrics':
   with METRICS_LOCK:
     metrics=(f'# HELP kooora_http_responses_total JSON API responses\n# TYPE kooora_http_responses_total counter\nkooora_http_responses_total {HTTP_REQUESTS}\n'
              f'# HELP kooora_http_server_errors_total JSON API 5xx responses\n# TYPE kooora_http_server_errors_total counter\nkooora_http_server_errors_total {HTTP_ERRORS}\n')
   b=metrics.encode(); self.send_response(200); self.send_header('Content-Type','text/plain; version=0.0.4; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b); return
  if p.path=='/api/admin/monitoring':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   try:
    with connect() as c:
     db_counts={name:int(c.execute('SELECT COUNT(*) FROM '+name).fetchone()[0])
                for name in ('matches','teams','leagues','users','events')}
    with METRICS_LOCK: counters={'http_requests':HTTP_REQUESTS,'http_5xx':HTTP_ERRORS}
    return self.send_json({'service':'kooora-pro','database':{'engine':PRIMARY_STORE.backend,'ready':True,'counts':db_counts},
       'cache':{'backend':APP_CACHE.backend},'sessions':{'admin_backend':TOKENS.backend,'user_backend':USER_TOKENS.backend},
        'stream_events':STREAM_BUS.health(),'topology':topology_status(),
        'canonical_store':canonical_store_status(),'postgres':postgres_probe_cached(),'provider':{
       'configured':bool(API_KEY) or espn_enabled(),'mode':provider_mode()},
       'http':counters,'player_profiles':{'endpoint':'/api/hub/players/{id}',
       'intelligence_endpoint':'/api/hub/players/{id}/intelligence',
       'search_endpoint':'/api/search?type=player','source_completeness_required':True}})
   except Exception as exc:
    return self.send_json({'error':'monitoring snapshot unavailable','detail':type(exc).__name__},503)
  if p.path=='/api/health':
   canonical_status=canonical_store_status()
   return self.send_json({'ok':canonical_status['ready'],'service':'kooora-pro','mode':provider_mode(),'provider':'espn' if espn_enabled() else ('api-football' if API_KEY else None),'database':PRIMARY_STORE.backend,'canonical_store':canonical_status,'provider_configured':bool(API_KEY) or espn_enabled(),'cache_backend':APP_CACHE.backend,'session_backend':USER_TOKENS.backend,'postgres':postgres_probe_cached(),'engine':ENGINE.health_snapshot()},200 if canonical_status['ready'] else 503)
  if p.path=='/api/health/ready':
   try:
    with connect() as c:
     c.execute('SELECT 1').fetchone()
    sessions_ready=(not REQUIRE_SHARED_SESSIONS or
                    (TOKENS.backend=='redis' and USER_TOKENS.backend=='redis'))
    event_status=STREAM_BUS.health()
    topology=topology_status()
    canonical_status=canonical_store_status()
    if not canonical_status['ready']:
     return self.send_json({'ok':False,'service':'kooora-pro','ready':False,
      'database':PRIMARY_STORE.backend,'canonical_store':canonical_status,
      'error':'canonical_store_unavailable'},503)
    if not sessions_ready:
     return self.send_json({'ok':False,'service':'kooora-pro','ready':False,
      'database':PRIMARY_STORE.backend,'session_backend':'unavailable',
      'error':'shared_sessions_unavailable'},503)
    if not event_status['ready']:
     return self.send_json({'ok':False,'service':'kooora-pro','ready':False,
      'database':PRIMARY_STORE.backend,'stream_events':event_status,
      'error':'distributed_stream_events_unavailable'},503)
    if not topology['ready']:
     return self.send_json({'ok':False,'service':'kooora-pro','ready':False,
      'database':PRIMARY_STORE.backend,'topology':topology,
      'error':topology['reason'] or 'primary_database_not_shared'},503)
    return self.send_json({'ok':True,'service':'kooora-pro','ready':True,'database':PRIMARY_STORE.backend,
     'cache_backend':APP_CACHE.backend,'session_backend':USER_TOKENS.backend,
     'stream_events':event_status,'topology':topology,
     'canonical_store':canonical_status})
   except Exception:
    return self.send_json({'ok':False,'service':'kooora-pro','ready':False,'database':'unavailable'},503)
  if p.path=='/api/integration/status':
   return self.send_json({'service':'kooora-pro-integration','contract_version':'1.0','adapters':{'open-matchroom':{'available':True,'transport':'rest-json' if RestConfig.from_env('OPENMATCHROOM') else 'export-adapter','configured':RestConfig.from_env('OPENMATCHROOM') is not None,'connected':False,'note':'REST connector configured; reachability is verified only during an explicit sync.' if RestConfig.from_env('OPENMATCHROOM') else 'Normalization adapter ready; set OPENMATCHROOM_URL to configure REST access.'},'football-portal':{'available':True,'transport':'rest-json' if RestConfig.from_env('FOOTBALL_PORTAL') else 'export-adapter','configured':RestConfig.from_env('FOOTBALL_PORTAL') is not None,'connected':False,'note':'REST connector configured; reachability is verified only during an explicit sync.' if RestConfig.from_env('FOOTBALL_PORTAL') else 'Normalization adapter ready; set FOOTBALL_PORTAL_URL to configure REST access.'},'api-football':{'available':bool(API_KEY),'transport':'provider-v3','connected':False,'note':'Key configured; connectivity is only verified on a provider request.' if API_KEY else 'API key not configured.'}},'canonical_entities':['leagues','teams','players','fixtures','events','lineups','statistics'],'authority':{'leagues':'football-portal/api-football','teams':'football-portal/api-football','players':'football-portal/api-football','fixtures':'football-portal/api-football (OpenMatchroom editorial fields retained)','events':'provider data preferred; OpenMatchroom manual events retained','lineups':'open-matchroom'}})
  if p.path=='/api/search':
   term=(q.get('q',[''])[0] or '').strip()
   if len(term)<2:return self.send_json({'error':'q must contain at least 2 characters'},400)
   if len(term)>80:return self.send_json({'error':'q must be at most 80 characters'},400)
   try: limit=min(50,max(1,int(q.get('limit',['20'])[0])))
   except (TypeError,ValueError):return self.send_json({'error':'limit must be an integer'},400)
   kind=(q.get('type',['all'])[0] or 'all').lower()
   if kind not in {'all','match','player','team','league'}:return self.send_json({'error':'type must be all, match, player, team or league'},400)
   cache_key='search:'+json.dumps([term,kind,limit],ensure_ascii=False)
   cached=APP_CACHE.get(cache_key)
   if cached is not None:return self.send_json(cached)
   items,source=self.matches(); needle=fold_accents(term)
   results=self._search_collect(items,term,kind,limit)
   # Abbreviation expansion (audit defect 2026-12-11): 'psg' found
   # nothing; search the expanded name too, deduped by type+id.
   for expanded in search_expansions(term):
    _seen_keys={(x.get('type'),str(x.get('id'))) for x in results}
    for row in self._search_collect(items,expanded,kind,limit):
     if (row.get('type'),str(row.get('id'))) not in _seen_keys:
      results.append(row)
   if contains_arabic(term):
    # Arabic expansion (cycle 111): the site is Arabic-first and the
    # search overlay sends the typed query verbatim, but stored names
    # are Latin, so an Arabic query could never match. Expand it to
    # the Latin names whose Arabic display name matches (shipped
    # teams-ar.json + LEAGUE_NAMES) and run the same three sources
    # for each; players have no Arabic-name source in the repo, so
    # Arabic player queries honestly stay empty -- no invented data.
    names=arabic_names()
    by_key={(x.get('type'),str(x.get('id'))):x for x in results}
    for latin,_arabic_name in names.expand(term):
     for row in self._search_collect(items,latin,kind,limit):
      key=(row.get('type'),str(row.get('id')))
      rank=names.rank_result(row,term)
      if key in by_key:
       current=by_key[key]
       current['_ar_rank']=min(current.get('_ar_rank',4),rank)
       continue
      row['_ar_rank']=rank
      by_key[key]=row
      results.append(row)
   # Relevance first (cycle 109): exact name, then whole-word match, then
   # word-prefix, then substring; type and folded name only break ties.
   # An Arabic expansion ranks on its own Arabic name (cycle 111).
   results.sort(key=lambda x:(min(_search_rank(x,needle),x.get('_ar_rank',4)),x.get('type',''),fold_accents(str(x.get('name') or x.get('home') or '')),str(x.get('id') or '')))
   for row in results:row.pop('_ar_rank',None)
   response={'query':term,'type':kind,'items':results[:limit],'total':len(results),'source':source}
   APP_CACHE.set(cache_key,response,SEARCH_CACHE_TTL)
   return self.send_json(response)
  if p.path=='/api/matches':
   items,source=self.matches(); status=q.get('status',[None])[0]; search=q.get('q',[''])[0].strip(); league=q.get('league',[None])[0] or q.get('league_id',[None])[0]
   date_from=q.get('from',[None])[0]; date_to=q.get('to',[None])[0]
   if status:
    # Status groups mirror the frontend's own sets (app.js
    # LIVE_STATUSES / FINISHED_STATUSES): 'live' is 1H/2H/HT/ET/...,
    # never the literal status 'LIVE', so exact equality alone made
    # ?status=live return zero items while matches were live
    # (audit cycle 104). Exact statuses keep exact matching.
    group=status.strip().upper()
    if group=='LIVE':items=[m for m in items if str(m.get('status','')).upper() in _LIVE_STATUSES]
    elif group in ('FINISHED','RESULTS'):items=[m for m in items if str(m.get('status','')).upper() in _FINISHED_STATUSES]
    elif group=='UPCOMING':items=[m for m in items if str(m.get('status','')).upper() not in _LIVE_STATUSES and str(m.get('status','')).upper() not in _FINISHED_STATUSES]
    else:items=[m for m in items if str(m.get('status','')).upper()==group]
   if league:
    # Audit cycle 114: league_id is an alias for league (same trap
    # cycle 113 closed for standings), and the value is resolved to
    # the canonical display name stored on matches — a slug never
    # matched, so ?league=ger.1 silently returned zero matches.
    # Unresolvable values keep the old exact-name comparison.
    _slug=espn_provider.resolve_league(league)
    if _slug:league=espn_provider.LEAGUES[_slug][0]
    items=[m for m in items if m.get('league')==league]
   if search:items=[m for m in items if fold_accents(search) in fold_accents(m.get('home','')+' '+m.get('away','')+' '+m.get('league',''))]
   if date_from:items=[m for m in items if (m.get('kickoff') or '')[:10]>=date_from]
   if date_to:items=[m for m in items if (m.get('kickoff') or '')[:10]<=date_to]
   items.sort(key=lambda m:(m.get('kickoff') or '',str(m.get('id',''))))
   try:page=max(1,int(q.get('page',['1'])[0]));limit=min(250,max(1,int(q.get('limit',['50'])[0])))
   except (TypeError,ValueError):return self.send_json({'error':'page and limit must be integers'},400)
   total=len(items);start=(page-1)*limit;items=items[start:start+limit]
   items=_enrich_match_logos(items)
   stale=any(tag in source for tag in ('stale','stored-boot','fallback'))
   return self.send_json({'items':items,'source':source,'updated_at':int(time.time()),'stale':stale,'pagination':{'page':page,'limit':limit,'total':total,'pages':(total+limit-1)//limit}})
  if p.path=='/api/calendar':
   raw_from=q.get('from',[None])[0];raw_to=q.get('to',[raw_from])[0]
   if not raw_from:return self.send_json({'error':'from date is required (YYYY-MM-DD)'},400)
   try:
    if len(raw_from)!=10 or len(raw_to)!=10 or raw_from[4:5]!='-' or raw_from[7:8]!='-' or raw_to[4:5]!='-' or raw_to[7:8]!='-':raise ValueError('non-canonical date format')
    start_date=date.fromisoformat(raw_from);end_date=date.fromisoformat(raw_to)
   except (TypeError,ValueError):return self.send_json({'error':'dates must use YYYY-MM-DD format'},400)
   if end_date<start_date:return self.send_json({'error':'to date must be on or after from date'},400)
   if (end_date-start_date).days>61:return self.send_json({'error':'calendar range cannot exceed 62 days'},400)
   items,source=self.matches();selected=[]
   for match in items:
    kickoff=str(match.get('kickoff') or '')
    if start_date.isoformat()<=kickoff[:10]<=end_date.isoformat():selected.append(match)
   selected.sort(key=lambda m:(m.get('kickoff') or '',str(m.get('id',''))))
   grouped={}
   for match in selected:grouped.setdefault(str(match.get('kickoff',''))[:10],[]).append(match)
   days=[{'date':day,'matches':grouped[day]} for day in sorted(grouped)]
   return self.send_json({'from':start_date.isoformat(),'to':end_date.isoformat(),'source':source,'days':days,'total_matches':len(selected)})
  if p.path.startswith('/api/matches/') and p.path.endswith('/h2h'):
   parts=p.path.strip('/').split('/')
   if len(parts)!=4:return self.send_json({'error':'invalid match route'},404)
   match_id=urllib.parse.unquote(parts[2]);fixture=self.fixture_for_detail(match_id)
   if not fixture:return self.send_json({'error':'match not found'},404)
   with connect() as c:
    team_ids=c.execute('SELECT home_id,away_id FROM matches WHERE id=?',(match_id,)).fetchone()
    if not team_ids:return self.send_json({'error':'match teams are unavailable'},404)
    rows=[dict(r) for r in c.execute('''SELECT m.id,m.kickoff,m.status,m.home_score,m.away_score,ht.name AS home,at.name AS away,m.home_id,m.away_id
      FROM matches m JOIN teams ht ON ht.id=m.home_id JOIN teams at ON at.id=m.away_id
      WHERE m.id<>? AND ((m.home_id=? AND m.away_id=?) OR (m.home_id=? AND m.away_id=?))
      ORDER BY m.kickoff DESC LIMIT 10''',(match_id,team_ids['home_id'],team_ids['away_id'],team_ids['away_id'],team_ids['home_id']))]
   home_wins=draws=away_wins=0
   for row in rows:
    if row['home_score'] is None or row['away_score'] is None or row['status'] not in {'FT','AET','PEN'}:continue
    home_score=row['home_score'] if row['home_id']==team_ids['home_id'] else row['away_score']
    away_score=row['away_score'] if row['away_id']==team_ids['away_id'] else row['home_score']
    if home_score>away_score:home_wins+=1
    elif home_score<away_score:away_wins+=1
    else:draws+=1
   recent=[{k:v for k,v in row.items() if k not in {'home_id','away_id'}} for row in rows]
   return self.send_json({'fixture_id':match_id,'home_team':fixture.get('home'),'away_team':fixture.get('away'),'sample_size':len(rows),'completed_matches':home_wins+draws+away_wins,'summary':{'home_team_wins':home_wins,'draws':draws,'away_team_wins':away_wins},'recent':recent,'note':'Historical results are calculated only from locally stored matches; this is not a complete historical database.'})
  if p.path=='/api/leagues':
   # Phase 6: served from the engine's team_metadata cache (24 h)
   # over an indexed SQL read — no per-request catalogue parse.
   result=ENGINE.leagues()
   return self.send_json({'items':result['items'],'source':result['source'],'updated_at':result['updated_at'],'stale':result['stale']})
  if p.path in {'/api/hub/leagues','/api/hub/teams','/api/hub/players'}:
   entity_type=p.path.rsplit('/',1)[-1][:-1]
   try:
    limit=min(100,max(1,int(q.get('limit',['50'])[0]))); offset=max(0,int(q.get('offset',['0'])[0]))
    # Audit cycle 118: `league` is an alias for `league_id` (cycles
    # 113/114/115 convention — league wins when both are present), and
    # the hub search gets the primary store so the league filter can
    # derive team-to-league links from stored matches instead of
    # silently ignoring the filter (teams) or matching nothing
    # (players, transfer-records only).
    league_param=(q.get('league',[''])[0].strip()
                  or q.get('league_id',[''])[0].strip()) or None
    return self.send_json(GlobalDataHub(CANONICAL_DB, primary_connect=connect).search(entity_type,q.get('q',[''])[0],limit,offset,
        q.get('team_id',[None])[0],league_param))
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},400)
  if p.path=='/api/hub/transfers':
   try:
    limit=min(100,max(1,int(q.get('limit',['50'])[0])))
    hub=GlobalDataHub(CANONICAL_DB)
    items=hub.transfers(q.get('player_id',[None])[0],limit,q.get('team_id',[None])[0],
        q.get('league_id',[None])[0],q.get('transfer_type',[None])[0])
    return self.send_json({'items':items,'count':len(items),'filters':{
        'player_id':q.get('player_id',[None])[0],'team_id':q.get('team_id',[None])[0],
        'league_id':q.get('league_id',[None])[0],'transfer_type':q.get('transfer_type',[None])[0]}})
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},400)
  if p.path.startswith('/api/hub/players/') and p.path.endswith('/intelligence'):
   from services.api.player_intelligence import PlayerIntelligence
   player_id=urllib.parse.unquote(p.path.split('/')[4])
   report=PlayerIntelligence(CANONICAL_DB).report(player_id)
   return self.send_json({'item':report} if report else {'error':'player not found'},200 if report else 404)
  if p.path=='/api/hub/players/compare':
   from services.api.player_intelligence import PlayerIntelligence
   first=q.get('player_a',[''])[0].strip(); second=q.get('player_b',[''])[0].strip()
   if not first or not second:return self.send_json({'error':'player_a and player_b are required'},400)
   try:
    result=PlayerIntelligence(CANONICAL_DB).compare(first,second)
    return self.send_json({'item':result} if result else {'error':'one or both players not found'},200 if result else 404)
   except ValueError as exc:return self.send_json({'error':str(exc)},400)
  if p.path=='/api/hub/talent':
   from services.api.player_intelligence import PlayerIntelligence, discover_talent
   try:
    minimum=max(1,min(1000,int(q.get('min_appearances',['5'])[0])))
    limit=max(1,min(100,int(q.get('limit',['25'])[0])))
    # Egress guard (2026-12-11): bulk candidates (two reads) plus
    # the intelligence-board cache; this used to run 500 per-player
    # reports, each pulling the whole statistics table.
    _tk=f"int:hub-talent:{minimum}:{limit}"
    _th=APP_CACHE.get(_tk)
    if isinstance(_th,dict):return self.send_json(_th)
    engine=PlayerIntelligence(CANONICAL_DB)
    result=discover_talent(engine.talent_candidates(500),minimum,limit)
    APP_CACHE.set(_tk,result,INTELLIGENCE_TTL)
    return self.send_json(result)
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},400)
  if p.path=='/api/scouting/players':
   from services.api.scouting import ScoutingEngine
   try:
    position=q.get('position',[''])[0].strip().casefold()
    search=fold_accents(q.get('q',[''])[0].strip())
    limit=max(1,min(100,int(q.get('limit',['50'])[0])))
    # Neon quota guard (audit cycle 30): profiles() scans the whole
    # store per call (canonical catalogue + derived lineups/events);
    # cache the filtered payload like the other intelligence boards.
    _sck=f"int:scouting-players:{position}:{search}:{limit}"
    _sch=APP_CACHE.get(_sck)
    if isinstance(_sch,dict):return self.send_json(_sch)
    engine=ScoutingEngine(CANONICAL_DB); items=engine.profiles()
    if position:items=[x for x in items if x['position_group']==position]
    if search:items=[x for x in items if search in fold_accents(x['player'])]
    source=('derived-from-stored-lineups-and-events' if items and items[0].get('identity')=='derived-from-stored-lineups'
            else 'canonical-player-attributes-and-linked-statistics')
    result={'items':items[:limit],'count':len(items),'source':source}
    APP_CACHE.set(_sck,result,INTELLIGENCE_TTL)
    return self.send_json(result)
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},400)
  if p.path=='/api/scouting/players/similar':
   from services.api.scouting import ScoutingEngine, compare_similar_players
   player_id=q.get('player_id',[''])[0].strip()
   if not player_id:return self.send_json({'error':'player_id is required'},400)
   try:
    result=compare_similar_players(ScoutingEngine(CANONICAL_DB).profiles(),player_id,int(q.get('limit',['10'])[0]))
    return self.send_json({'item':result} if result else {'error':'player not found'},200 if result else 404)
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},400)
  if p.path.startswith('/api/scouting/teams/'):
   from services.api.scouting import ScoutingEngine
   parts=[urllib.parse.unquote(x) for x in p.path.strip('/').split('/')]
   if len(parts)<4:return self.send_json({'error':'invalid scouting route'},404)
   team_id=parts[3]; engine=ScoutingEngine(CANONICAL_DB)
   try:
    if len(parts)==5 and parts[4] in {'squad','report.json'}:
     formation=q.get('formation',['4-3-3'])[0]
     item=engine.team_report(team_id,formation,int(q.get('minimum_appearances',['1'])[0]))
     if not item:return self.send_json({'error':'team not found'},404)
     if parts[4]=='report.json':
      body=json.dumps(item,ensure_ascii=False,indent=2).encode()
      self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8')
      self.send_header('Content-Disposition',f'attachment; filename="kooora-squad-{urllib.parse.quote(team_id,safe="")}.json"')
      self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body);return
     return self.send_json({'item':item})
    if len(parts)==5 and parts[4]=='needs':
     item=engine.team_report(team_id)
     return self.send_json({'item':item['squad_balance']} if item else {'error':'team not found'},200 if item else 404)
    if len(parts)==5 and parts[4]=='recommendations':
     item=engine.recommendations(team_id,int(q.get('min_appearances',['5'])[0]),int(q.get('limit',['20'])[0]))
     return self.send_json(item if item else {'error':'team not found'},200 if item else 404)
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},400)
   return self.send_json({'error':'unknown scouting route'},404)
  if p.path.startswith('/api/hub/'):
   # parts includes the 'api' segment: ['api','hub',<type>,<id>(,<extra>)]
   parts=[urllib.parse.unquote(x) for x in p.path.split('/') if x]
   if len(parts)==5 and parts[2]=='players' and parts[4]=='career':
    item=GlobalDataHub(CANONICAL_DB).career(parts[3])
    return self.send_json({'item':item} if item else {'error':'player not found'},200 if item else 404)
   if len(parts)==5 and parts[2]=='teams' and parts[4]=='transfer-stats':
    item=GlobalDataHub(CANONICAL_DB).team_transfer_stats(parts[3])
    return self.send_json({'item':item} if item else {'error':'team not found'},200 if item else 404)
   if len(parts)==4 and parts[2] in {'leagues','teams','players'}:
    entity_type=parts[2][:-1]
    item=GlobalDataHub(CANONICAL_DB).profile(entity_type,parts[3])
    return self.send_json({'item':item} if item else {'error':'entity not found'},200 if item else 404)
  if p.path=='/api/reports':
   try:limit=min(50,max(1,int(q.get('limit',['20'])[0])))
   except (TypeError,ValueError):return self.send_json({'error':'limit must be an integer'},400)
   with connect() as c:reports=[newsroom.public_item(r) for r in newsroom.list_reports(c,'published',limit)]
   return self.send_json({'items':reports,'source':'kooora-pro','count':len(reports),'note':'Match reports generated by KOOORA PRO from its own stored match data and published after human editorial review.'})
  if p.path.startswith('/api/reports/'):
   report_id=urllib.parse.unquote(p.path[len('/api/reports/'):]).strip('/')
   if not report_id or '/' in report_id:return self.send_json({'error':'report not found'},404)
   with connect() as c:report=newsroom.get_report(c,report_id)
   if not report or report.get('status')!='published':return self.send_json({'error':'report not found'},404)
   item=newsroom.public_item(report)
   item['paragraphs']=[x for x in str(report.get('body') or '').split('\n\n') if x.strip()]
   return self.send_json({'item':item,'source':'kooora-pro'})
  if p.path=='/api/admin/reports' or p.path.startswith('/api/admin/reports/'):
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   if p.path=='/api/admin/reports':
    status=q.get('status',['draft'])[0]
    if status not in {'draft','published','archived','all'}:return self.send_json({'error':'invalid status'},400)
    with connect() as c:rows=newsroom.list_reports(c,status,200)
    items=[{'id':r['id'],'match_id':r['match_id'],'league':r['league'],'headline':r['headline'],
            'status':r['status'],'verification_ok':bool(r['verification'].get('ok')),
            'verification_failures':r['verification'].get('failures',[]),
            'generated_by':r['generated_by'],'edited_by':r['edited_by'],
            'published_by':r['published_by'],'created_at':r['created_at'],
            'updated_at':r['updated_at'],'published_at':r['published_at']} for r in rows]
    return self.send_json({'items':items,'count':len(items),'status':status})
   report_id=urllib.parse.unquote(p.path[len('/api/admin/reports/'):])
   if not report_id or '/' in report_id:return self.send_json({'error':'invalid report route'},404)
   with connect() as c:report=newsroom.get_report(c,report_id)
   if not report:return self.send_json({'error':'report not found'},404)
   return self.send_json({'item':report})
  if p.path=='/api/news':
   try:limit=min(50,max(1,int(q.get('limit',['10'])[0])))
   except (TypeError,ValueError):return self.send_json({'error':'limit must be an integer'},400)
   # Phase 10: our own published match reports lead the news payload,
   # clearly labelled as KOOORA PRO reports and never merged silently
   # into provider headlines.
   with connect() as c:own_reports=[newsroom.public_item(r) for r in newsroom.list_reports(c,'published',50)]
   if not espn_enabled():
    if own_reports:
     return self.send_json({'items':own_reports[:limit],'source':'kooora-pro','provider':'kooora-pro','available':True,'reports':len(own_reports),'total':len(own_reports),'note':'League headlines require the live ESPN data provider (DATA_PROVIDER=espn); showing KOOORA PRO match reports only.'})
    return self.send_json({'items':[],'source':'unavailable','provider':None,'available':False,'note':'League news requires the live ESPN data provider (DATA_PROVIDER=espn).'})
   # Audit cycle 114: league_id is an alias for league (same trap
   # cycle 113 closed for standings); resolve_league + the 400
   # below already handle slugs and unknown values.
   league_param=q.get('league',[''])[0].strip() or q.get('league_id',[''])[0].strip()
   if league_param:
    slug=espn_provider.resolve_league(league_param)
    if not slug:return self.send_json({'error':'unknown league'},400)
    slugs=[slug]
   else:slugs=espn_provider.configured_leagues()
   # Phase 2: headlines come through the FreeSportsDataEngine —
   # per-league 30-minute freshness, concurrent cold fetches,
   # stale-while-revalidate background refresh and per-league failure
   # isolation replace the old serial 22-league fan-out on a 30 s
   # cache (9.57 s measured in the Phase 1 audit).
   news=ENGINE.news_for_leagues(slugs,50)
   items=[];failures=news['failures']
   for slug in slugs:
    league_news=news['leagues'].get(slug)
    if league_news:items.extend(league_news['items'] or [])
   if slugs and failures==len(slugs):
    return self.send_json({'items':[],'source':'espn','provider':'espn','available':False,'note':'League news is temporarily unavailable from the provider.'})
   seen=set();unique=[]
   for item in items:
    key=item.get('link') or item.get('headline')
    if key in seen:continue
    seen.add(key);unique.append(item)
   unique.sort(key=lambda x:str(x.get('published') or ''),reverse=True)
   if league_param:
    league_name=espn_provider.LEAGUES.get(slugs[0],(slugs[0],))[0]
    own_reports=[r for r in own_reports if r.get('league')==league_name]
   merged=own_reports+unique
   return self.send_json({'items':merged[:limit],'source':'espn','provider':'espn','available':True,'reports':len(own_reports),'league':espn_provider.LEAGUES.get(slugs[0],(slugs[0],))[0] if league_param else None,'total':len(merged),'updated_at':news['updated_at'],'stale':news['stale']})
  if p.path.startswith('/api/teams/') and p.path.endswith('/hub'):
   # Iteration 53: per-club hub — profile, squad, fixtures, results,
   # stats, all aggregated from stored records only.
   team_ref=urllib.parse.unquote(p.path[len('/api/teams/'):-len('/hub')])
   if not team_ref or '/' in team_ref:return self.send_json({'error':'invalid team route'},404)
   # Egress guard (2026-12-11): one hub build reads the whole
   # player/team catalogue plus up to 20k lineup payloads from
   # Supabase; the hub is stored-data only, so cache it like the
   # intelligence boards instead of rebuilding per request (the
   # 20 s response cache left every audit probe and most visits
   # cold). 404s are not cached.
   _hk=f"hub:team:{team_ref.casefold()}"
   _hh=APP_CACHE.get(_hk)
   if isinstance(_hh,dict):return self.send_json({'item':_hh})
   hub=team_hub_module.build_team_hub(connect,CANONICAL_DB,team_ref)
   if hub is None:return self.send_json({'error':'team not found'},404)
   APP_CACHE.set(_hk,hub,INTELLIGENCE_TTL)
   return self.send_json({'item':hub})
  if p.path=='/api/teams':
   # Phase 6: engine team_metadata cache over an indexed SQL read
   # (see _teams_index) — no per-request catalogue parse.
   result=ENGINE.teams()
   return self.send_json({'items':result['items'],'source':result['source'],'updated_at':result['updated_at'],'stale':result['stale']})
  if p.path=='/api/events':
   match_id=q.get('match_id',[None])[0]
   with connect() as c:
    if match_id:
     rows=[dict(r) for r in c.execute('SELECT id,match_id,minute,type,detail,team,player,source FROM events WHERE match_id=? ORDER BY minute,id',(match_id,))]
    else:
     rows=[dict(r) for r in c.execute('SELECT id,match_id,minute,type,detail,team,player,source FROM events ORDER BY rowid DESC LIMIT 200')]
   return self.send_json({'items':rows,'note':None if rows else 'No verified event data is available.'})
  if p.path.startswith('/api/matches/') and p.path.endswith(('/center', '/centre')):
   parts=p.path.strip('/').split('/')
   if len(parts)!=4:return self.send_json({'error':'invalid match centre route'},404)
   match_id=urllib.parse.unquote(parts[2]);fixture=self.fixture_for_detail(match_id)
   if not fixture:return self.send_json({'error':'match not found'},404)
   with connect() as c:
    local_events=[dict(r) for r in c.execute('SELECT id,minute,type,detail,team,player,source FROM events WHERE match_id=? ORDER BY minute,id',(match_id,))]
   details=CanonicalStore(CANONICAL_DB).list_match_details(match_id,1000)
   centre=build_match_center(fixture,local_events,details)
   if espn_enabled() and match_id.startswith('espn-'):
    centre=espn_centre(fixture,centre,local_events,details)
   if match_id.startswith('espn-'):
    rated=ratings_module.match_ratings(CanonicalStore(CANONICAL_DB),{match_id:fixture},match_id)
    if rated:
     centre['player_ratings']=[{'player':r['player'],'team':r['team'],'rating':r['rating'],'breakdown':r['breakdown'],'source':r['source'],'methodology_version':r['methodology_version']} for r in rated]
     centre['availability']['player_ratings']=True
    analytics=analytics_module.match_analytics(CanonicalStore(CANONICAL_DB),{match_id:fixture},match_id)
    if analytics:centre['xg_estimate']=analytics['xg']
   broadcast=BroadcastGuide(BROADCAST_GUIDE_PATH).for_match(fixture.get('league'),match_id)
   if broadcast.get('channels') or broadcast.get('commentator'):centre['broadcast']=broadcast
   return self.send_json(centre)
  if p.path.startswith('/api/matches/'):
   match_id=urllib.parse.unquote(p.path.rsplit('/',1)[-1])
   found=self.fixture_for_detail(match_id)
   if not found:return self.send_json({'error':'match not found'},404)
   with connect() as c: events=[dict(r) for r in c.execute('SELECT id,minute,type,detail,team,player,source FROM events WHERE match_id=? ORDER BY minute,id',(match_id,))]
   found['events']=events
   return self.send_json({'item':found})
  if p.path=='/api/admin/me':
   principal=self.principal()
   if not principal:return self.send_json({'error':'unauthorized'},401)
   return self.send_json(principal)
  if p.path=='/api/admin/integration/summary':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   store=CanonicalStore(CANONICAL_DB)
   return self.send_json({'counts':store.counts(),'recent_runs':store.recent_sync_runs(10)})
  if p.path=='/api/admin/integration/sync-runs':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   store=CanonicalStore(CANONICAL_DB)
   return self.send_json({'items':store.recent_sync_runs(50)})
  if p.path=='/api/admin/integration/match-details':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   fixture_id=q.get('fixture_id',[''])[0].strip()
   if not fixture_id:return self.send_json({'error':'fixture_id is required'},400)
   try:limit=min(1000,max(1,int(q.get('limit',['300'])[0])))
   except ValueError:return self.send_json({'error':'limit must be an integer'},400)
   items=CanonicalStore(CANONICAL_DB).list_match_details(fixture_id,limit)
   return self.send_json({'fixture_id':fixture_id,'items':items,'count':len(items)})
  if p.path=='/api/admin/integration/identity-review':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   source=q.get('source',[None])[0]; entity_type=q.get('entity_type',[None])[0]
   if entity_type and entity_type not in {'league','team','player'}:return self.send_json({'error':'entity_type must be league, team or player'},400)
   items=CanonicalStore(CANONICAL_DB).pending_source_records(source,entity_type,100)
   return self.send_json({'items':items,'count':len(items)})
  if p.path=='/api/admin/integration/entities':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   entity_type=q.get('entity_type',[''])[0]
   if entity_type not in {'league','team','player'}:return self.send_json({'error':'entity_type must be league, team or player'},400)
   return self.send_json({'items':CanonicalStore(CANONICAL_DB).list_entities(entity_type,200)})
  if p.path=='/api/admin/integration/identity-suggestions':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   source=q.get('source',[''])[0]; entity_type=q.get('entity_type',[''])[0]; external_id=q.get('external_id',[''])[0]
   if not all((source,external_id)) or entity_type not in {'league','team','player'}:return self.send_json({'error':'source, external_id and valid entity_type are required'},400)
   try:
    from services.api.sync.identity_review import suggest_identity_matches
    items=suggest_identity_matches(CanonicalStore(CANONICAL_DB),entity_type,source,external_id)
    return self.send_json({'items':items,'automatic_linking':False})
   except ValueError as exc:return self.send_json({'error':str(exc)},404)
  if p.path=='/api/admin/community/reports':
   if not self.authorized_for(p.path) or self.principal()['role'] not in {'admin','reviewer'}:return self.send_json({'error':'unauthorized'},401)
   status=q.get('status',['pending'])[0]
   if status not in {'pending','reviewed','dismissed','all'}:return self.send_json({'error':'invalid status'},400)
   with connect() as c:
    sql='SELECT r.*,u.username AS reporter FROM community_reports r JOIN users u ON u.id=r.reporter_id'
    params=[]
    if status!='all':sql+=' WHERE r.status=?';params.append(status)
    sql+=' ORDER BY r.created_at DESC LIMIT 200'
    rows=[dict(x) for x in c.execute(sql,params)]
   return self.send_json({'items':rows,'count':len(rows),'status':status})
  if p.path=='/api/admin/audit':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   with connect() as c: rows=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 100')]
   return self.send_json({'items':rows})
  if p.path=='/api/admin/summary':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   with connect() as c:return self.send_json({'matches':c.execute('SELECT COUNT(*) FROM matches').fetchone()[0],'teams':c.execute('SELECT COUNT(*) FROM teams').fetchone()[0],'leagues':c.execute('SELECT COUNT(*) FROM leagues').fetchone()[0],'events':c.execute('SELECT COUNT(*) FROM events').fetchone()[0]})
  if p.path=='/api/admin/monetization/subscriptions':
   if not self.authorized_for(p.path):return self.send_json({'error':'unauthorized'},401)
   with connect() as c:
    rows=[dict(r) for r in c.execute('SELECT s.id,s.user_id,u.username,s.provider,s.status,s.amount,s.currency,s.period_start,s.period_end,s.cancelled_at,s.created_at,s.updated_at FROM subscriptions s JOIN users u ON u.id=s.user_id ORDER BY s.created_at DESC LIMIT 200')]
    events=[dict(r) for r in c.execute('SELECT id,subscription_id,provider,event_type,detail,created_at FROM payment_events ORDER BY id DESC LIMIT 100')]
   return self.send_json({'mode':monetization.monetization_mode(),'ads_enabled':monetization.ads_enabled(),'premium_enabled':monetization.premium_enabled(),'items':rows,'events':events,'count':len(rows),'note':'Test-provider ledger only; no real payments or revenue exist in this phase.'})
  if p.path in {'/api/catalog/teams','/api/catalog/leagues','/api/catalog/players'}:
   entity_type={'/api/catalog/teams':'team','/api/catalog/leagues':'league','/api/catalog/players':'player'}[p.path]
   query=q.get('q',[''])[0].strip()
   try:
    page=max(1,int(q.get('page',['1'])[0]));limit=min(100,max(1,int(q.get('limit',['50'])[0])))
   except ValueError:return self.send_json({'error':'page and limit must be integers'},400)
   store=CanonicalStore(CANONICAL_DB)
   canonical,total=store.search_entities(entity_type,query,limit,(page-1)*limit)
   items=[{'id':x['id'],'name':x['display_name'],'country':x['attributes'].get('country',''),'kind':'canonical','updated_at':x['updated_at']} for x in canonical]
   if entity_type=='team':
    with connect() as c: legacy=[dict(r) for r in c.execute('SELECT id,name,country FROM teams WHERE name LIKE ? ORDER BY name LIMIT ?',('%'+query+'%',limit))]
    if not legacy:
     # Accent-insensitive fallback (cycle 83): SQL LIKE cannot fold
     # accents, so scan the small catalogue table in Python.
     _folded=fold_accents(query)
     with connect() as c: _catalog=[dict(r) for r in c.execute('SELECT id,name,country FROM teams ORDER BY name')]
     legacy=[r for r in _catalog if _folded in fold_accents(r['name'])][:limit]
    seen={x['id'] for x in items};items.extend({**x,'kind':'match-catalog'} for x in legacy if x['id'] not in seen)
   elif entity_type=='league':
    with connect() as c: legacy=[dict(r) for r in c.execute('SELECT id,name,country FROM leagues WHERE name LIKE ? ORDER BY name LIMIT ?',('%'+query+'%',limit))]
    if not legacy:
     # Accent-insensitive fallback (cycle 83): SQL LIKE cannot fold
     # accents, so scan the small catalogue table in Python.
     _folded=fold_accents(query)
     with connect() as c: _catalog=[dict(r) for r in c.execute('SELECT id,name,country FROM leagues ORDER BY name')]
     legacy=[r for r in _catalog if _folded in fold_accents(r['name'])][:limit]
    seen={x['id'] for x in items};items.extend({**x,'kind':'match-catalog'} for x in legacy if x['id'] not in seen)
   elif entity_type=='player' and total==0:
    # Phase 5: no canonical player entities — fall back to profiles
    # derived from stored lineups/events (honest fields only).
    # Audit cycle 120: pass stored goal events too, so players known
    # only from OpenLigaDB / football-json appear; pairs are matched
    # in Python because SQL LIKE cannot fold accents (cycle 83).
    from services.api.derived_players import derived_player_profiles
    with connect() as _c:
     _pairs=_events_table_player_pairs(_c)
     if query:
      _pairs=[(_n,_t) for _n,_t in _pairs if fold_accents(query) in fold_accents(_n)]
      _extra=[]
      for _n,_t in _pairs: _extra.extend(_events_table_rows(_c,_n,_t))
     else:
      _extra=_events_table_rows(_c)
    derived=[p for p in derived_player_profiles(store, extra_events=_extra)
             if not query or fold_accents(query) in fold_accents(str(p['player']))]
    total=len(derived)
    items=[{'id':p['player_id'],'name':p['player'],'country':'','kind':'derived-from-stored-lineups',
            'team':p['team'],'position':p['position'],'appearances':p['appearances'],
            'goals':p['goals'],'assists':p['assists']} for p in derived[(page-1)*limit:(page-1)*limit+limit]]
   total=max(total,len(items))
   return self.send_json({'items':items,'pagination':{'page':page,'limit':limit,'total':total,'pages':(total+limit-1)//limit},'source':'stored-catalogue'})
  if p.path.startswith('/api/catalog/teams/') or p.path.startswith('/api/catalog/leagues/') or p.path.startswith('/api/catalog/players/'):
   parts=p.path.strip('/').split('/');kind=parts[2] if len(parts)>2 else '';entity_id=urllib.parse.unquote(parts[3]) if len(parts)>3 else ''
   if not entity_id:return self.send_json({'error':'entity id is required'},400)
   entity_type={'teams':'team','leagues':'league','players':'player'}.get(kind)
   if not entity_type:return self.send_json({'error':'unknown catalogue type'},404)
   canonical=CanonicalStore(CANONICAL_DB).get_entity(entity_type,entity_id)
   if canonical:
    item={'id':canonical['id'],'name':canonical['display_name'],'entity_type':entity_type,'attributes':canonical['attributes'],'sources':canonical['sources'],'updated_at':canonical['updated_at'],'data_status':'imported-canonical'}
   elif entity_type in {'team','league'}:
    table='teams' if entity_type=='team' else 'leagues'
    with connect() as c:row=c.execute(f'SELECT id,name,country FROM {table} WHERE id=?',(entity_id,)).fetchone()
    if not row:return self.send_json({'error':'catalogue entity not found'},404)
    item={**dict(row),'entity_type':entity_type,'sources':[],'data_status':'match-catalog'}
   elif entity_type=='player':
    # Audit cycle 120: resolve derived ids for players known only
    # from stored goal events (no ESPN records) via the events table.
    from services.api.derived_players import derived_player_id, derived_player_profiles
    with connect() as _c:
     _pairs=_events_table_player_pairs(_c)
     _match=next(((_n,_t) for _n,_t in _pairs if derived_player_id(_n,_t)==entity_id),None)
     _extra=_events_table_rows(_c,_match[0],_match[1]) if _match else []
    derived=next((p for p in derived_player_profiles(CanonicalStore(CANONICAL_DB), extra_events=_extra)
                  if p['player_id']==entity_id),None)
    if not derived:return self.send_json({'error':'catalogue entity not found'},404)
    item={'id':derived['player_id'],'name':derived['player'],'entity_type':'player',
          'attributes':{'position':derived['position'],'team':derived['team'],
                        'appearances':derived['appearances'],'goals':derived['goals'],
                        'assists':derived['assists']},
          'sources':derived['sources'],'data_status':'derived-from-stored-lineups'}
   else:return self.send_json({'error':'catalogue entity not found'},404)
   if entity_type=='team':
    with connect() as c:item['matches']=[dict(r) for r in c.execute('SELECT m.id,m.league_id,m.kickoff,m.status,m.minute,m.home_score,m.away_score,ht.name AS home,at.name AS away FROM matches m LEFT JOIN teams ht ON ht.id=m.home_id LEFT JOIN teams at ON at.id=m.away_id WHERE m.home_id=? OR m.away_id=? ORDER BY m.kickoff DESC LIMIT 30',(entity_id,entity_id))]
   elif entity_type=='league':
    with connect() as c:item['matches']=[dict(r) for r in c.execute('SELECT m.id,m.kickoff,m.status,m.minute,m.home_score,m.away_score,ht.name AS home,at.name AS away FROM matches m LEFT JOIN teams ht ON ht.id=m.home_id LEFT JOIN teams at ON at.id=m.away_id WHERE m.league_id=? ORDER BY m.kickoff DESC LIMIT 50',(entity_id,))]
   else:
    with connect() as c:goals=c.execute("SELECT COUNT(*) FROM events WHERE player=? AND lower(type) IN ('goal','penalty_goal')",(item['name'],)).fetchone()[0]
    item['recorded_goals']=goals
    item['statistics_note']='Goals count only locally stored, explicitly recorded events; no external live statistics are inferred.'
   return self.send_json({'item':item})
  if p.path in {'/api/predictions/match','/api/predictions/evaluate','/api/predictions/compare'}:
   from services.api.predictions import predict_match, evaluate_walk_forward, evaluate_models
   try:
    # Audit cycle 115: `league` is an alias for `league_id` (`league`
    # wins when both are present; empty falls back), and the value is
    # resolved to the stored id via _stored_league_id — the reverse of
    # the cycle-113/114 trap, where this filter silently ignored
    # `league` and slugs matched no stored row.
    _league_param=(q.get('league',[''])[0].strip() or q.get('league_id',[''])[0].strip()) or None
    league_id=_stored_league_id(_league_param) if _league_param else None
    with connect() as c:
     history=[dict(r) for r in c.execute("""SELECT id,league_id,home_id,away_id,kickoff,status,home_score,away_score,source
       FROM matches WHERE lower(source)<>'demo' ORDER BY kickoff,id""")]
     if p.path.endswith('/evaluate'):
      minimum=max(6,min(5000,int(q.get('min_train',['12'])[0])))
      # Gap fix (Phases 2+3 verification): the walk-forward evaluation
      # is cached in the engine's DomainCache under the 'evaluation'
      # domain (6 h freshness). The key carries a fingerprint of the
      # history it was computed from (row count + last fixture id), so
      # newly stored results mint a fresh entry instead of serving
      # stale metrics; note_results_changed also invalidates the domain
      # when a provider refresh lands.
      fingerprint=f"{len(history)}:{history[-1].get('id') if history else ''}"
      cache_key=f"{league_id or 'all'}:{minimum}:{fingerprint}"
      entry=ENGINE.cache.get_fresh('evaluation',cache_key)
      if entry is not None and entry.get('payload') is not None:
       return self.send_json(entry['payload'])
      result=evaluate_walk_forward(history,league_id,minimum)
      ENGINE.cache.put('evaluation',cache_key,source='stored-history',payload=result)
      return self.send_json(result)
     if p.path.endswith('/compare'):
      minimum=max(6,min(5000,int(q.get('min_train',['12'])[0])))
      fingerprint=f"{len(history)}:{history[-1].get('id') if history else ''}"
      cache_key=f"compare:{league_id or 'all'}:{minimum}:{fingerprint}"
      entry=ENGINE.cache.get_fresh('evaluation',cache_key)
      if entry is not None and entry.get('payload') is not None:
       return self.send_json(entry['payload'])
      result=evaluate_models(history,league_id,minimum)
      ENGINE.cache.put('evaluation',cache_key,source='stored-history',payload=result)
      return self.send_json(result)
     fixture_id=q.get('fixture_id',[None])[0]
     if fixture_id:
      target=next((r for r in history if str(r['id'])==str(fixture_id)),None)
      if not target:return self.send_json({'error':'fixture not found in non-demo stored match catalogue'},404)
      home_id,away_id=target['home_id'],target['away_id']
      league_id=league_id or target['league_id']
     else:
      home_id=q.get('home_id',[None])[0];away_id=q.get('away_id',[None])[0]
     if q.get('model',['poisson'])[0].strip().lower()=='elo':
      from services.api.elo import predict_elo
      result=predict_elo(history,home_id,away_id,league_id)
     else:
      result=predict_match(history,home_id,away_id,league_id)
     if fixture_id:result['fixture'].update({'fixture_id':str(fixture_id),'kickoff':target.get('kickoff')})
     payload={'item':result,'data_source':'stored-non-demo-completed-fixtures'}
     if monetization.premium_enabled():
      # Phase 9 gate: 1X2 headline probabilities stay public; expected
      # goals and the extended markets are the premium detail.
      _,premium=self.viewer_premium()
      payload['item'],locked=monetization.gate_prediction(result,premium)
      payload['premium']=premium;payload['premium_locked']=locked
     return self.send_json(payload)
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},422)
  if p.path=='/api/stats/rankings':
   from services.api.rankings import (parse_season, rank_players,
                                     rank_teams, season_label)
   kind=q.get('type',['team'])[0].strip().lower()
   metric=q.get('metric',['points' if kind=='team' else 'goals'])[0].strip().lower()
   league=q.get('league',[''])[0].strip() or q.get('league_id',[''])[0].strip()
   # Audit cycle 114: league_id is an alias for league (same trap
   # cycle 113 closed for standings), and the value is resolved to
   # the canonical display name the SQL matches (l.name) — a slug
   # matched neither l.name nor l.id ('league:bundesliga'), so
   # ?league=ger.1 silently returned an empty ranking. Unresolvable
   # values keep the old exact comparison.
   _slug=espn_provider.resolve_league(league) if league else None
   if _slug:league=espn_provider.LEAGUES[_slug][0]
   # Audit cycle 116: the ranking mixed every stored season — live
   # Bundesliga counted 1,323 finished matches (Bayern 136 played /
   # 314 points, duplicate spellings as separate rows) while the
   # live standings show 18 teams. `season` now defaults to the
   # current season (1 July – 30 June, by kickoff date); `season=all`
   # keeps the old all-seasons behaviour explicitly. A match with no
   # kickoff date cannot be placed in a season, so scoped queries
   # exclude it. The endpoint is API-only (the frontend never calls
   # it), so the default change touches no rendered page.
   try:_window=parse_season(q.get('season',[''])[0])
   except ValueError as exc:return self.send_json({'error':str(exc)},400)
   _season_label='all' if _window is None else season_label(int(_window[0][:4]))
   _date_sql="";_date_params=()
   if _window is not None:
    _date_sql=" AND m.kickoff>=? AND m.kickoff<?"
    _date_params=(_window[0],_window[1])
   # Neon quota fix (cycle 17): both kinds read the whole matches or
   # events table per call; cache per params.
   _kk=f"int:rankings:{kind}:{metric}:{league}:{_season_label}:{q.get('limit',[''])[0]}"
   _kh=APP_CACHE.get(_kk)
   if isinstance(_kh,dict):return self.send_json(_kh)
   if kind=='team':
    with connect() as c:
     matches=[dict(r) for r in c.execute("SELECT l.name AS league,ht.id AS home_id,ht.name AS home,at.id AS away_id,at.name AS away,m.status,m.home_score,m.away_score FROM matches m JOIN teams ht ON ht.id=m.home_id JOIN teams at ON at.id=m.away_id LEFT JOIN leagues l ON l.id=m.league_id WHERE (?='' OR l.name=? OR l.id=?)"+_date_sql,(league,league,league)+_date_params)]
    # Audit cycle 245: resolve stored team names to canonical ids
    # before ranking, so spelling variants merge (rank_teams docstring).
    # One unpaged catalogue read (list_all_entities); best-effort —
    # any canonical-store failure keeps the old raw-id ranking. The
    # endpoint result is APP_CACHE-cached per params, so this runs on
    # cache miss only.
    _resolve=None
    try:
     from services.api.providers.identity import team_key as _tk
     _by_key={}
     for _t in CanonicalStore(CANONICAL_DB).list_all_entities('team'):
      _names=[_t.get('display_name')]+list((_t.get('attributes') or {}).get('aliases') or [])
      for _n in _names:
       if _n:_by_key.setdefault(_tk(_n),(_t['id'],_t.get('display_name') or _n))
     _resolve=lambda _name:_by_key.get(_tk(_name))
    except Exception:
     _resolve=None
    try:result=rank_teams(matches,metric,resolve=_resolve)
    except ValueError as exc:return self.send_json({'error':str(exc)},400)
   elif kind=='player':
    try:limit=min(100,max(1,int(q.get('limit',['50'])[0])))
    except ValueError:return self.send_json({'error':'limit must be an integer'},400)
    with connect() as c:
     events=[dict(r) for r in c.execute("SELECT e.player,e.type,e.team,e.match_id FROM events e JOIN matches m ON m.id=e.match_id LEFT JOIN leagues l ON l.id=m.league_id WHERE m.status IN ('FT','AET','PEN') AND (?='' OR l.name=? OR l.id=?)"+_date_sql,(league,league,league)+_date_params)]
    try:result=rank_players(events,metric,limit)
    except ValueError as exc:return self.send_json({'error':str(exc)},400)
   else:return self.send_json({'error':'type must be team or player'},400)
   result.update({'league_filter':league or None,'ranking_type':kind,'season':_season_label})
   APP_CACHE.set(_kk,result,INTELLIGENCE_TTL)
   return self.send_json(result)
  if p.path=='/api/stats/top-scorers':
   try:limit=min(100,max(1,int(q.get('limit',['20'])[0])))
   except ValueError:return self.send_json({'error':'limit must be an integer'},400)
   # Audit cycle 117: the board mixed every stored season (same
   # class cycle 116 fixed for rankings) — `season` now defaults to
   # the current season (1 July – 30 June, by match kickoff, via
   # services.api.rankings.parse_season); `season=all` keeps the old
   # all-seasons behaviour explicitly. The frontend calls this board
   # with no season parameter, so the stats page and the league page
   # now render the current season's scorers. A match with no
   # kickoff date cannot be placed in a season, so scoped queries
   # exclude it; the cache key carries the season.
   from services.api.rankings import parse_season as _parse_season
   from services.api.rankings import season_label as _season_label_fn
   try:_window=_parse_season(q.get('season',[''])[0])
   except ValueError as exc:return self.send_json({'error':str(exc)},400)
   _season_label='all' if _window is None else _season_label_fn(int(_window[0][:4]))
   _date_sql="";_date_params=()
   if _window is not None:
    _date_sql=" AND m.kickoff>=? AND m.kickoff<?"
    _date_params=(_window[0],_window[1])
   # Neon quota fix (cycle 17): reads the whole events table per call.
   _ck=f"int:top-scorers:{limit}:{_season_label}"
   _ch=APP_CACHE.get(_ck)
   if isinstance(_ch,dict):return self.send_json(_ch)
   # Phase 5: scorers and assists share ONE derivation path — the
   # stored events the rankings endpoint already counts — via
   # services.api.player_leaderboards. (Previously top-assists read a
   # separate canonical path and the two boards disagreed.)
   from services.api.player_leaderboards import top_scorers as _top_scorers
   with connect() as c:
    events=[dict(r) for r in c.execute("SELECT e.player,e.type,e.team,e.match_id FROM events e JOIN matches m ON m.id=e.match_id WHERE m.status IN ('FT','AET','PEN')"+_date_sql,_date_params)]
   result=_top_scorers(events,limit)
   result['season']=_season_label
   for item in result['items']:item['team']=item['teams'][0] if item['teams'] else ''
   APP_CACHE.set(_ck,result,INTELLIGENCE_TTL)
   return self.send_json(result)
  if p.path=='/api/stats/top-assists':
   try:limit=min(100,max(1,int(q.get('limit',['20'])[0])))
   except ValueError:return self.send_json({'error':'limit must be an integer'},400)
   # Audit cycle 117: same season scoping as top-scorers above
   # (cycle 116 class) — default current season, `season=all` keeps
   # the old behaviour, unparseable value answers 400, cache key
   # carries the season.
   from services.api.rankings import parse_season as _parse_season2
   from services.api.rankings import season_label as _season_label_fn2
   try:_window2=_parse_season2(q.get('season',[''])[0])
   except ValueError as exc:return self.send_json({'error':str(exc)},400)
   _season_label2='all' if _window2 is None else _season_label_fn2(int(_window2[0][:4]))
   _date_sql2="";_date_params2=()
   if _window2 is not None:
    _date_sql2=" AND m.kickoff>=? AND m.kickoff<?"
    _date_params2=(_window2[0],_window2[1])
   # Neon quota fix (cycle 17): scans ALL persisted event payloads per
   # call; cache per limit.
   _ak2=f"int:top-assists:{limit}:{_season_label2}"
   _ah2=APP_CACHE.get(_ak2)
   if isinstance(_ah2,dict):return self.send_json(_ah2)
   from services.api.player_leaderboards import top_assists as _top_assists
   with connect() as c:
    events=[dict(r) for r in c.execute("SELECT e.id,e.player,e.type,e.team,e.match_id FROM events e JOIN matches m ON m.id=e.match_id WHERE m.status IN ('FT','AET','PEN')"+_date_sql2,_date_params2)]
   # The primary events table has no assist column: enrich each goal
   # event with the assist recorded on the persisted canonical payload
   # for the same event id, then count with the shared rule.
   assists_by_id={}
   for row in CanonicalStore(CANONICAL_DB).source_records('espn','event'):
    payload=row['payload']
    if not isinstance(payload,dict):
     continue
    if payload.get('assist'):assists_by_id[str(payload.get('id'))]=payload['assist']
   for event in events:
    assist=assists_by_id.get(str(event.get('id')))
    if assist:event['assist']=assist
   result=_top_assists(events,limit)
   result['season']=_season_label2
   for item in result['items']:item['team']=item['teams'][0] if item['teams'] else ''
   APP_CACHE.set(_ak2,result,INTELLIGENCE_TTL)
   return self.send_json(result)
  if p.path=='/api/players/profile':
   name=q.get('player',[''])[0].strip(); team=q.get('team',[None])[0]
   if not name:return self.send_json({'error':'player query parameter is required'},400)
   items,_=self.matches(); matches_by_id={str(m.get('id')):m for m in items}
   store=CanonicalStore(CANONICAL_DB)
   # Audit cycle 120: pass the player's stored goal events as well —
   # scorers known only from OpenLigaDB / football-json have no ESPN
   # source records, so without them the leaderboards linked to a 404
   # profile for the top scorer.
   with connect() as c: extra=_events_table_rows(c, name, team)
   profile=player_data_module.build_player_profile(store,matches_by_id,name,team,extra_events=extra)
   if profile is None:
    # Audit cycle 57: the player SEO page links by slug
    # (seo_pages.player_id_for: ``abdallah-sima--lens``), but the profile
    # endpoint only matched the display name, so ``?player=abdallah-sima``
    # answered 404. Resolve the slug to the stored display name and retry;
    # the exact-name path above is untouched, and ``name`` is rebound so
    # the ratings loop below matches the resolved display name too.
    resolved=player_data_module.resolve_player_name_by_slug(store,name,team)
    if not resolved:
     # Audit cycle 120: the slug may name a player known only from
     # stored goal events (no ESPN records for the resolver above to
     # find); resolve it against the events table's distinct names.
     with connect() as c: pairs=_events_table_player_pairs(c)
     resolved=next((p for p,_t in pairs if seo_pages.slugify(p)==seo_pages.slugify(name) and (team is None or str(_t or '').strip().casefold()==str(team).strip().casefold())), None)
    if resolved:
     name=resolved
     with connect() as c: extra=_events_table_rows(c, name, team)
     profile=player_data_module.build_player_profile(store,matches_by_id,name,team,extra_events=extra)
   if profile is None:return self.send_json({'error':'no persisted player data for this player','note':'Player data is persisted for finished matches by services/workers/sync_player_data.py; players from matches without a persisted summary have no profile yet.'},404)
   finished=[m for m in items if str(m.get('status')) in ('FT','AET','PEN')]
   covered={str(r['payload'].get('fixture_id') or '') for r in store.source_records('espn','lineup')}
   profile['coverage']={'matches_with_player_data':len(covered & {str(m.get('id')) for m in finished}),
                        'finished_matches':len(finished)}
   rated=[]
   for item in profile['history']:
    if not item.get('played'):continue
    for entry in ratings_module.match_ratings(store,matches_by_id,item['match_id']):
     if entry['player'].casefold()==name.casefold():
      item['rating']=entry['rating']; item['rating_breakdown']=entry['breakdown']; rated.append(entry['rating']); break
   if rated:profile['totals']['average_rating']=round(sum(rated)/len(rated),2)
   profile['methodology_version']=ratings_module.VERSION
   return self.send_json(profile)
  if p.path=='/api/ratings/elo':
   from services.api.elo import compute_elo, predict_elo
   # Audit cycle 115: same alias + stored-id resolution as the
   # predictions handlers above (reverse of the cycle-113/114 trap).
   _league_param=(q.get('league',[''])[0].strip() or q.get('league_id',[''])[0].strip()) or None
   league_id=_stored_league_id(_league_param) if _league_param else None
   home_id=q.get('home_id',[None])[0];away_id=q.get('away_id',[None])[0]
   # Neon quota fix (cycle 17): this branch reads the whole matches
   # table (~3.6 MB from Neon) on every call; cache per params.
   _ek=f"int:elo:{league_id or ''}:{home_id or ''}:{away_id or ''}"
   _eh=APP_CACHE.get(_ek)
   if isinstance(_eh,dict):return self.send_json(_eh)
   with connect() as c:
    history=[dict(r) for r in c.execute("""SELECT id,league_id,home_id,away_id,kickoff,status,home_score,away_score,source
      FROM matches WHERE lower(source)<>'demo' ORDER BY kickoff,id""")]
   try:
    if home_id and away_id:
     _er={'item':predict_elo(history,home_id,away_id,league_id)}
     APP_CACHE.set(_ek,_er,INTELLIGENCE_TTL)
     return self.send_json(_er)
   except ValueError as exc:return self.send_json({'error':str(exc)},422)
   _er=compute_elo(history,league_id)
   APP_CACHE.set(_ek,_er,INTELLIGENCE_TTL)
   return self.send_json(_er)
  if p.path=='/api/ratings/methodology':
   return self.send_json(ratings_module.methodology())
  if p.path=='/api/ratings/match':
   match_id=q.get('match',[''])[0].strip()
   if not match_id:return self.send_json({'error':'match query parameter is required'},400)
   # Neon quota fix (cycle 17): match_ratings() re-scans ALL persisted
   # lineups and events per call. Cache the raw payload only while the
   # premium gate is off — when premium is on, the payload depends on
   # the viewer, so no cross-viewer caching.
   _rk='int:ratings-match:'+match_id
   if not monetization.premium_enabled():
    _rh=APP_CACHE.get(_rk)
    if isinstance(_rh,dict):return self.send_json(_rh)
   items,_=self.matches(); matches_by_id={str(m.get('id')):m for m in items}
   if match_id not in matches_by_id:
    stored=self.fixture_for_detail(match_id)
    if stored is None:return self.send_json({'error':'match not found'},404)
    matches_by_id[match_id]=stored
   rows=ratings_module.match_ratings(CanonicalStore(CANONICAL_DB),matches_by_id,match_id)
   if not rows:return self.send_json({'error':'no persisted player data for this match','note':'Ratings are computed from persisted lineups and events (services/workers/sync_player_data.py).'},404)
   payload={'match_id':match_id,'items':rows,'source':ratings_module.SOURCE,'methodology_version':ratings_module.VERSION}
   if monetization.premium_enabled():
    # Phase 9 gate: the per-component breakdown is the premium detail;
    # headline ratings stay public. Inert unless premium is enabled.
    _,premium=self.viewer_premium()
    payload['items'],locked=monetization.gate_ratings(rows,premium)
    payload['premium']=premium;payload['premium_locked']=locked
   else:
    APP_CACHE.set(_rk,payload,INTELLIGENCE_TTL)
   return self.send_json(payload)
  if p.path=='/api/ratings/season':
   try:limit=min(100,max(1,int(q.get('limit',['20'])[0])));min_apps=max(1,int(q.get('min_appearances',['1'])[0]))
   except ValueError:return self.send_json({'error':'limit and min_appearances must be integers'},400)
   # Neon quota fix (cycle 17): season_ratings() re-scans ALL persisted
   # lineups and events per call; cache per params.
   _sk=f"int:ratings-season:{limit}:{min_apps}"
   _sh=APP_CACHE.get(_sk)
   if isinstance(_sh,dict):return self.send_json(_sh)
   items,_=self.matches(); matches_by_id={str(m.get('id')):m for m in items}
   rows=ratings_module.season_ratings(CanonicalStore(CANONICAL_DB),matches_by_id,limit,min_apps)
   _sr={'items':rows,'source':ratings_module.SOURCE,'methodology_version':ratings_module.VERSION}
   APP_CACHE.set(_sk,_sr,INTELLIGENCE_TTL)
   return self.send_json(_sr)
  if p.path=='/api/ratings/team-of-the-week':
   # Neon quota fix (cycle 17): team_of_the_week() re-scans ALL persisted
   # lineups and events per call; cache it.
   _th=APP_CACHE.get('int:team-of-the-week')
   if isinstance(_th,dict):return self.send_json(_th)
   items,_=self.matches(); matches_by_id={str(m.get('id')):m for m in items}
   _tr=ratings_module.team_of_the_week(CanonicalStore(CANONICAL_DB),matches_by_id)
   APP_CACHE.set('int:team-of-the-week',_tr,INTELLIGENCE_TTL)
   return self.send_json(_tr)
  if p.path=='/api/analytics/match':
   match_id=q.get('match',[''])[0].strip()
   if not match_id:return self.send_json({'error':'match query parameter is required'},400)
   # Neon quota fix (cycle 17): match_analytics() re-scans ALL persisted
   # statistics and events per call. Cache the raw result only while the
   # premium gate is off — when premium is on, the payload depends on
   # the viewer, so no cross-viewer caching.
   _ak='int:analytics-match:'+match_id
   if not monetization.premium_enabled():
    _ah=APP_CACHE.get(_ak)
    if isinstance(_ah,dict):return self.send_json(_ah)
   items,_=self.matches(); matches_by_id={str(m.get('id')):m for m in items}
   if match_id not in matches_by_id:
    stored=self.fixture_for_detail(match_id)
    if stored is None:return self.send_json({'error':'match not found'},404)
    matches_by_id[match_id]=stored
   result=analytics_module.match_analytics(CanonicalStore(CANONICAL_DB),matches_by_id,match_id)
   if result is None:return self.send_json({'error':'no persisted statistics for this match','note':'Visual analytics are drawn only from persisted team statistics and events (services/workers/sync_player_data.py).'},404)
   if monetization.premium_enabled():
    # Phase 9 gate: the estimated-xG detail block is the premium detail;
    # comparison bars and timeline stay public.
    _,premium=self.viewer_premium()
    result,locked=monetization.gate_analytics(result,premium)
    result['premium']=premium;result['premium_locked']=locked
   else:
    APP_CACHE.set(_ak,result,INTELLIGENCE_TTL)
   return self.send_json(result)
  if p.path=='/api/broadcast/guide':
   region=q.get('region',['MENA'])[0].strip().upper() or 'MENA'
   guide=BroadcastGuide(BROADCAST_GUIDE_PATH)
   return self.send_json({'region':region,'entries':guide.list_entries(region),'guide':{'kind':'editorial-guide','note':'Editorial guide — not a live data feed. Rights change; verify with the broadcaster.'}})
  if p.path=='/api/broadcast/match':
   match_id=q.get('match',[''])[0].strip(); region=q.get('region',['MENA'])[0].strip().upper() or 'MENA'
   if not match_id:return self.send_json({'error':'match query parameter is required'},400)
   items,_=self.matches(); fixture=next((m for m in items if str(m.get('id'))==match_id),None)
   if not fixture:return self.send_json({'error':'match not found'},404)
   return self.send_json(BroadcastGuide(BROADCAST_GUIDE_PATH).for_match(fixture.get('league'),match_id,region))
  if p.path=='/api/stats/standings':
   # Audit cycle 113 (2026-12-03): league_id is an alias for league.
   # Sibling endpoints (/api/predictions/*, /api/hub/*) name the
   # parameter league_id, so ?league_id=ger.1 silently fell back to
   # the default Premier League table — the same silent-wrong-table
   # trap cycle 49 closed for an unresolvable league value. league
   # wins when both are present; an empty league falls back to
   # league_id. Both branches below share this one variable.
   league=q.get('league',[''])[0].strip() or q.get('league_id',[''])[0].strip()
   if espn_enabled():
    # Audit cycle 49 (2026-11-30): an unresolvable league used to fall
    # back silently to the first configured league, so
    # /api/stats/standings?league=sau.1 served the Premier League table
    # while labelling it league_filter=sau.1. The /api/news endpoint
    # already answers 'unknown league' 400 for the same input — mirror
    # it here instead of serving the wrong league's table. No league
    # parameter keeps the old default (first configured league).
    slug=espn_provider.resolve_league(league) if league else None
    if league and slug is None:
     return self.send_json({'error':'unknown league'},400)
    slug=slug or espn_provider.configured_leagues()[0]
    try:
     table=ENGINE.standings(slug);rows=table['items']
     return self.send_json({'items':rows,'league_filter':league or espn_provider.LEAGUES.get(slug,(slug,))[0],'source':'espn','verified_live_feed':not table['stale'],'provider':'espn','league_slug':slug,'updated_at':table['updated_at'],'stale':table['stale']})
    except Exception as e:
     print('ESPN standings error:',e)
   with connect() as c:matches=[dict(r) for r in c.execute("SELECT l.name AS league,ht.id AS home_id,ht.name AS home,at.id AS away_id,at.name AS away,m.home_score,m.away_score FROM matches m JOIN teams ht ON ht.id=m.home_id JOIN teams at ON at.id=m.away_id LEFT JOIN leagues l ON l.id=m.league_id WHERE m.status IN ('FT','AET','PEN') AND m.home_score IS NOT NULL AND m.away_score IS NOT NULL AND (?='' OR l.name=? OR l.id=?)",(league,league,league))]
   table={}
   for match in matches:
    for side in ('home','away'):
     tid=match[side+'_id'];name=match[side];gf=match[side+'_score'];ga=match['away_score' if side=='home' else 'home_score']
     row=table.setdefault(tid,{'team_id':tid,'team':name,'played':0,'won':0,'drawn':0,'lost':0,'gf':0,'ga':0,'gd':0,'points':0})
     row['played']+=1;row['gf']+=gf;row['ga']+=ga
     if gf>ga:row['won']+=1;row['points']+=3
     elif gf==ga:row['drawn']+=1;row['points']+=1
     else:row['lost']+=1
   rows=list(table.values())
   for row in rows:row['gd']=row['gf']-row['ga']
   rows.sort(key=lambda x:(-x['points'],-x['gd'],-x['gf'],x['team'].casefold()))
   return self.send_json({'items':rows,'league_filter':league or None,'source':'locally-recorded-final-results','verified_live_feed':False})
  if p.path=='/api/push/config':
   return self.send_json({'supported':True,'vapid_configured':push_delivery.vapid_configured(),'vapid_public_key':os.getenv('VAPID_PUBLIC_KEY','').strip() or None,'delivery':('web-push delivery worker ready (services/workers/push_worker.py)' if push_delivery.vapid_configured() else 'web-push delivery requires server-side VAPID private key and sender configuration'),'page_notifications':'available while the site is open and notification permission is granted'})
  if p.path=='/api/monetization/config':
   principal=None;ent=None
   token=self.user_token()
   if token:
    principal=user_principal(token)
    if principal:
     with connect() as c:ent=monetization.entitlement(c,principal['id'])
   return self.send_json(monetization.public_config(principal,ent))
  if p.path in {'/api/account/me','/api/favorites','/api/notifications','/api/notification-preferences','/api/personalized/home','/api/push/subscriptions','/api/premium/status'}:
   principal=user_principal(self.user_token())
   if not principal:return self.send_json({'error':'unauthorized'},401)
   if p.path=='/api/account/me':return self.send_json({'id':principal['id'],'username':principal['username'],'email':principal['email']})
   if p.path=='/api/premium/status':
    if not monetization.premium_enabled():return self.send_json({'error':'premium is not enabled'},404)
    with connect() as c:ent=monetization.entitlement(c,principal['id'])
    return self.send_json({'premium':ent['premium'],'premium_until':ent['premium_until'],'source':ent['source'],'subscription':ent['subscription'],'price':monetization.price_config(),'mode':monetization.monetization_mode(),'ads_suppressed':bool(ent['premium']) and monetization.ads_enabled()})
   if p.path=='/api/personalized/home':
    with connect() as c: followed=[dict(r) for r in c.execute('SELECT entity_type,entity_id FROM favorites WHERE user_id=?',(principal['id'],))]
    team_ids={x['entity_id'] for x in followed if x['entity_type']=='team'}
    league_ids={x['entity_id'] for x in followed if x['entity_type']=='league'}
    items,_=self.matches(); selected=[]
    for match in items:
     home_id='team:'+str(match.get('home','')).lower().replace(' ','-')
     away_id='team:'+str(match.get('away','')).lower().replace(' ','-')
     league_id='league:'+str(match.get('league','')).lower().replace(' ','-')
     if home_id in team_ids or away_id in team_ids or league_id in league_ids:selected.append(match)
    selected.sort(key=lambda x:(x.get('kickoff') or '',str(x.get('id',''))))
    return self.send_json({'items':selected[:50],'followed_count':len(followed),'personalized':bool(followed),'note':'Recommendations are based only on followed teams and competitions in locally available fixtures.'})
   if p.path=='/api/push/subscriptions':
    with connect() as c: rows=[dict(r) for r in c.execute('SELECT created_at,updated_at FROM push_subscriptions WHERE user_id=?',(principal['id'],))]
    return self.send_json({'count':len(rows),'items':rows,'vapid_configured':bool(os.getenv('VAPID_PUBLIC_KEY','').strip())})
   with connect() as c:
    if p.path=='/api/favorites':
     rows=[dict(r) for r in c.execute('SELECT entity_type,entity_id,created_at FROM favorites WHERE user_id=? ORDER BY created_at DESC',(principal['id'],))]
     return self.send_json({'items':rows})
    if p.path=='/api/notifications':
     rows=[dict(r) for r in c.execute('SELECT id,category,title,body,match_id,event_id,created_at,read_at FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 100',(principal['id'],))]
     unread=c.execute('SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL',(principal['id'],)).fetchone()[0]
     return self.send_json({'items':rows,'unread_count':unread})
    row=c.execute('SELECT goals,red_cards,kickoff,full_time FROM notification_preferences WHERE user_id=?',(principal['id'],)).fetchone()
    return self.send_json({'preferences':dict(row) if row else {'goals':1,'red_cards':1,'kickoff':1,'full_time':1}})
  if p.path.startswith('/api/community/chat/') and p.path.endswith('/messages'):
   match_id=urllib.parse.unquote(p.path.split('/')[-2])
   try:limit=min(100,max(1,int(q.get('limit',['50'])[0])))
   except ValueError:return self.send_json({'error':'limit must be an integer'},400)
   viewer=user_principal(self.user_token()) if self.user_token() else None
   with connect() as c:
    if not c.execute('SELECT 1 FROM matches WHERE id=?',(match_id,)).fetchone():return self.send_json({'error':'match not found'},404)
    blocked=set()
    if viewer:
     blocked={r['blocked_id'] for r in c.execute('SELECT blocked_id FROM community_blocks WHERE blocker_id=? UNION SELECT muted_id FROM community_mutes WHERE muter_id=?',(viewer['id'],viewer['id']))}
    rows=[dict(r) for r in c.execute("SELECT m.id,m.match_id,m.user_id,u.username,m.content,m.created_at FROM community_chat_messages m JOIN users u ON u.id=m.user_id LEFT JOIN community_hidden_content h ON h.target_type='chat_message' AND h.target_id=m.id WHERE m.match_id=? AND u.active=1 AND h.target_id IS NULL ORDER BY m.created_at DESC LIMIT ?",(match_id,limit))]
   rows=[r for r in reversed(rows) if r['user_id'] not in blocked]
   return self.send_json({'match_id':match_id,'items':rows,'count':len(rows),'transport':'persisted-chat'})
  if p.path.startswith('/api/community/chat/') and p.path.endswith('/stream'):
   match_id=urllib.parse.unquote(p.path.split('/')[-2]);principal=user_principal(self.user_token()) if self.user_token() else None
   if not principal:return self.send_json({'error':'sign in to join live match chat'},401)
   with connect() as c:
    if not c.execute('SELECT 1 FROM matches WHERE id=?',(match_id,)).fetchone():return self.send_json({'error':'match not found'},404)
   return self.chat_stream(match_id,principal['id'],q.get('after',['0'])[0])
  if p.path=='/api/community/badges':
   principal=user_principal(self.user_token()) if self.user_token() else None
   if not principal:return self.send_json({'error':'sign in to view badges'},401)
   with connect() as c:
    uid=principal['id'];posts=c.execute('SELECT COUNT(*) FROM community_posts WHERE user_id=?',(uid,)).fetchone()[0]
    comments=c.execute('SELECT COUNT(*) FROM community_comments WHERE user_id=?',(uid,)).fetchone()[0]
    followers=c.execute('SELECT COUNT(*) FROM community_follows WHERE followed_id=?',(uid,)).fetchone()[0]
    votes=c.execute('SELECT COUNT(*) FROM community_votes WHERE user_id=?',(uid,)).fetchone()[0]
    reactions=c.execute('SELECT COUNT(*) FROM community_reactions WHERE user_id=?',(uid,)).fetchone()[0]
   metrics={'posts':posts,'comments':comments,'followers':followers,'poll_votes':votes,'reactions':reactions}
   rules=[('first_post','First Post','posts',1),('conversation_starter','Conversation Starter','posts',10),('match_analyst','Match Analyst','comments',25),('community_voice','Community Voice','followers',10),('poll_regular','Poll Regular','poll_votes',10),('fan_favorite','Fan Favorite','reactions',25)]
   badges=[{'id':bid,'name':name,'earned':metrics[key]>=threshold,'progress':min(metrics[key],threshold),'threshold':threshold} for bid,name,key,threshold in rules]
   return self.send_json({'user_id':uid,'metrics':metrics,'badges':badges})
  if p.path=='/api/community/blocks':
   principal=user_principal(self.user_token()) if self.user_token() else None
   if not principal:return self.send_json({'error':'sign in required'},401)
   with connect() as c:
    blocked=[dict(r) for r in c.execute('SELECT b.blocked_id,u.username,b.created_at FROM community_blocks b JOIN users u ON u.id=b.blocked_id WHERE b.blocker_id=? ORDER BY b.created_at DESC',(principal['id'],))]
    muted=[dict(r) for r in c.execute('SELECT m.muted_id,u.username,m.created_at FROM community_mutes m JOIN users u ON u.id=m.muted_id WHERE m.muter_id=? ORDER BY m.created_at DESC',(principal['id'],))]
   return self.send_json({'blocked':blocked,'muted':muted})
  if p.path=='/api/community/posts':
   try:limit=min(100,max(1,int(q.get('limit',['30'])[0])))
   except ValueError:return self.send_json({'error':'limit must be an integer'},400)
   where=[];params=[]
   for field in ('team_id','match_id'):
    value=q.get(field,[None])[0]
    if value:where.append(field+'=?');params.append(value)
   sql="SELECT p.id,p.user_id,u.username,p.team_id,p.match_id,p.content,p.created_at,(SELECT COUNT(*) FROM community_likes l WHERE l.post_id=p.id) AS likes,(SELECT COUNT(*) FROM community_comments c WHERE c.post_id=p.id) AS comments FROM community_posts p JOIN users u ON u.id=p.user_id WHERE u.active=1 AND NOT EXISTS (SELECT 1 FROM community_hidden_content h WHERE h.target_type='post' AND h.target_id=p.id)"
   if where:sql+=' AND '+' AND '.join(where)
   sql+=' ORDER BY p.created_at DESC LIMIT ?';params.append(limit)
   with connect() as c:rows=[dict(r) for r in c.execute(sql,params)]
   token=self.user_token();viewer=user_principal(token) if token else None
   if viewer and rows:
    with connect() as c:
     hidden_users={r['blocked_id'] for r in c.execute('SELECT blocked_id FROM community_blocks WHERE blocker_id=? UNION SELECT muted_id AS blocked_id FROM community_mutes WHERE muter_id=?',(viewer['id'],viewer['id']))}
    rows=[row for row in rows if row['user_id'] not in hidden_users]
   if viewer and rows:
    with connect() as c:
     liked={r['post_id'] for r in c.execute('SELECT post_id FROM community_likes WHERE user_id=? AND post_id IN ('+','.join('?' for _ in rows)+')',(viewer['id'],*[r['id'] for r in rows]))}
    for row in rows:row['liked_by_me']=row['id'] in liked
   if rows:
    ids=[r['id'] for r in rows]
    marks=','.join('?' for _ in ids)
    with connect() as c:
     counts={}
     for r in c.execute('SELECT post_id,reaction,COUNT(*) n FROM community_reactions WHERE post_id IN ('+marks+') GROUP BY post_id,reaction',ids):
      counts.setdefault(r['post_id'],{})[r['reaction']]=r['n']
     own={}
     if viewer:
      own={r['post_id']:r['reaction'] for r in c.execute('SELECT post_id,reaction FROM community_reactions WHERE user_id=? AND post_id IN ('+marks+')',(viewer['id'],*ids))}
    for row in rows:
     row['reactions']=counts.get(row['id'],{})
     row['my_reaction']=own.get(row['id'])
   return self.send_json({'items':rows,'count':len(rows),'scope':{'team_id':q.get('team_id',[None])[0],'match_id':q.get('match_id',[None])[0]}})
  if p.path.startswith('/api/community/teams/'):
   team_id=urllib.parse.unquote(p.path.rsplit('/',1)[-1])
   with connect() as c:
    team=c.execute('SELECT id,name,country FROM teams WHERE id=?',(team_id,)).fetchone()
    if not team:return self.send_json({'error':'team not found'},404)
    followers=c.execute("SELECT COUNT(*) FROM favorites WHERE entity_type='team' AND entity_id=?",(team_id,)).fetchone()[0]
    posts=[dict(r) for r in c.execute("SELECT p.id,p.user_id,u.username,p.team_id,p.match_id,p.content,p.created_at,(SELECT COUNT(*) FROM community_likes l WHERE l.post_id=p.id) likes,(SELECT COUNT(*) FROM community_comments cm WHERE cm.post_id=p.id) comments FROM community_posts p JOIN users u ON u.id=p.user_id WHERE u.active=1 AND p.team_id=? AND NOT EXISTS (SELECT 1 FROM community_hidden_content h WHERE h.target_type='post' AND h.target_id=p.id) ORDER BY p.created_at DESC LIMIT 30",(team_id,))]
   return self.send_json({'team':dict(team),'followers':followers,'posts':posts})
  if p.path.startswith('/api/community/users/'):
   username=urllib.parse.unquote(p.path.rsplit('/',1)[-1])
   with connect() as c:
    user=c.execute('SELECT id,username,created_at FROM users WHERE username=? COLLATE NOCASE AND active=1',(username,)).fetchone()
    if not user:return self.send_json({'error':'user not found'},404)
    uid=user['id'];followers=c.execute('SELECT COUNT(*) FROM community_follows WHERE followed_id=?',(uid,)).fetchone()[0]
    following=c.execute('SELECT COUNT(*) FROM community_follows WHERE follower_id=?',(uid,)).fetchone()[0]
    post_count=c.execute('SELECT COUNT(*) FROM community_posts WHERE user_id=?',(uid,)).fetchone()[0]
    recent=[dict(r) for r in c.execute("SELECT id,team_id,match_id,content,created_at FROM community_posts WHERE user_id=? AND NOT EXISTS (SELECT 1 FROM community_hidden_content h WHERE h.target_type='post' AND h.target_id=community_posts.id) ORDER BY created_at DESC LIMIT 20",(uid,))]
   viewer=user_principal(self.user_token()) if self.user_token() else None
   is_following=False
   if viewer:
    with connect() as c:is_following=bool(c.execute('SELECT 1 FROM community_follows WHERE follower_id=? AND followed_id=?',(viewer['id'],uid)).fetchone())
   return self.send_json({'profile':{'id':uid,'username':user['username'],'joined_at':user['created_at'],'followers':followers,'following':following,'post_count':post_count,'is_following':is_following},'posts':recent})
  if p.path=='/api/community/polls' or (p.path.startswith('/api/community/polls/') and p.path.count('/')==4):
   poll_id=p.path.rsplit('/',1)[-1] if p.path!='/api/community/polls' else ''
   with connect() as c:
    if p.path=='/api/community/polls':
     polls=[dict(r) for r in c.execute('SELECT p.*,u.username FROM community_polls p JOIN users u ON u.id=p.user_id ORDER BY p.created_at DESC LIMIT 50')]
    else:
     polls=[dict(r) for r in c.execute('SELECT p.*,u.username FROM community_polls p JOIN users u ON u.id=p.user_id WHERE p.id=?',(poll_id,))]
    viewer=user_principal(self.user_token()) if self.user_token() else None
    result=poll_results(c,polls,viewer)
   return self.send_json({'items':result,'count':len(result)})
  if p.path.startswith('/api/community/players/') and p.path.endswith('/ratings'):
   player_id=urllib.parse.unquote(p.path.split('/')[-2])
   with connect() as c:
    rows=[dict(r) for r in c.execute('SELECT r.rating,r.updated_at,u.username FROM community_player_ratings r JOIN users u ON u.id=r.user_id WHERE r.player_id=? ORDER BY r.updated_at DESC LIMIT 100',(player_id,))]
   return self.send_json({'player_id':player_id,'ratings':rows,'count':len(rows),'average':round(sum(x['rating'] for x in rows)/len(rows),2) if rows else None,'note':'Fan ratings are subjective community opinions, not official player performance scores.'})
  if p.path.startswith('/api/community/posts/') and p.path.endswith('/comments'):
   post_id=urllib.parse.unquote(p.path.split('/')[-2])
   with connect() as c:
    if not c.execute('SELECT 1 FROM community_posts WHERE id=?',(post_id,)).fetchone():return self.send_json({'error':'post not found'},404)
    rows=[dict(r) for r in c.execute("SELECT cm.id,cm.content,cm.created_at,u.username FROM community_comments cm JOIN users u ON u.id=cm.user_id WHERE u.active=1 AND cm.post_id=? AND NOT EXISTS (SELECT 1 FROM community_hidden_content h WHERE h.target_type='comment' AND h.target_id=cm.id) ORDER BY cm.created_at ASC LIMIT 100",(post_id,))]
   return self.send_json({'items':rows,'count':len(rows)})
  if p.path=='/api/community/posts':
   try:limit=min(100,max(1,int(q.get('limit',['30'])[0])))
   except ValueError:return self.send_json({'error':'limit must be an integer'},400)
   where=[];params=[]
   for field in ('team_id','match_id'):
    value=q.get(field,[None])[0]
    if value:where.append(field+'=?');params.append(value)
   sql='SELECT p.id,p.user_id,u.username,p.team_id,p.match_id,p.content,p.created_at,(SELECT COUNT(*) FROM community_likes l WHERE l.post_id=p.id) AS likes,(SELECT COUNT(*) FROM community_comments c WHERE c.post_id=p.id) AS comments FROM community_posts p JOIN users u ON u.id=p.user_id'
   if where:sql+=' WHERE '+' AND '.join(where)
   sql+=' ORDER BY p.created_at DESC LIMIT ?';params.append(limit)
   with connect() as c:rows=[dict(r) for r in c.execute(sql,params)]
   token=self.user_token();viewer=user_principal(token) if token else None
   if viewer and rows:
    with connect() as c:
     liked={r['post_id'] for r in c.execute('SELECT post_id FROM community_likes WHERE user_id=? AND post_id IN ('+','.join('?' for _ in rows)+')',(viewer['id'],*[r['id'] for r in rows]))}
    for row in rows:row['liked_by_me']=row['id'] in liked
   return self.send_json({'items':rows,'count':len(rows),'scope':{'team_id':q.get('team_id',[None])[0],'match_id':q.get('match_id',[None])[0]}})
  if p.path.startswith('/api/community/teams/'):
   team_id=urllib.parse.unquote(p.path.rsplit('/',1)[-1])
   with connect() as c:
    team=c.execute('SELECT id,name,country FROM teams WHERE id=?',(team_id,)).fetchone()
    if not team:return self.send_json({'error':'team not found'},404)
    followers=c.execute("SELECT COUNT(*) FROM favorites WHERE entity_type='team' AND entity_id=?",(team_id,)).fetchone()[0]
    posts=[dict(r) for r in c.execute('SELECT p.id,p.user_id,u.username,p.team_id,p.match_id,p.content,p.created_at,(SELECT COUNT(*) FROM community_likes l WHERE l.post_id=p.id) likes,(SELECT COUNT(*) FROM community_comments cm WHERE cm.post_id=p.id) comments FROM community_posts p JOIN users u ON u.id=p.user_id WHERE p.team_id=? ORDER BY p.created_at DESC LIMIT 30',(team_id,))]
   return self.send_json({'team':dict(team),'followers':followers,'posts':posts})
  if p.path.startswith('/api/community/users/'):
   username=urllib.parse.unquote(p.path.rsplit('/',1)[-1])
   with connect() as c:
    user=c.execute('SELECT id,username,created_at FROM users WHERE username=? COLLATE NOCASE AND active=1',(username,)).fetchone()
    if not user:return self.send_json({'error':'user not found'},404)
    uid=user['id'];followers=c.execute('SELECT COUNT(*) FROM community_follows WHERE followed_id=?',(uid,)).fetchone()[0]
    following=c.execute('SELECT COUNT(*) FROM community_follows WHERE follower_id=?',(uid,)).fetchone()[0]
    post_count=c.execute('SELECT COUNT(*) FROM community_posts WHERE user_id=?',(uid,)).fetchone()[0]
    recent=[dict(r) for r in c.execute('SELECT id,team_id,match_id,content,created_at FROM community_posts WHERE user_id=? ORDER BY created_at DESC LIMIT 20',(uid,))]
   viewer=user_principal(self.user_token()) if self.user_token() else None
   is_following=False
   if viewer:
    with connect() as c:is_following=bool(c.execute('SELECT 1 FROM community_follows WHERE follower_id=? AND followed_id=?',(viewer['id'],uid)).fetchone())
   return self.send_json({'profile':{'id':uid,'username':user['username'],'joined_at':user['created_at'],'followers':followers,'following':following,'post_count':post_count,'is_following':is_following},'posts':recent})
  if p.path=='/api/community/polls' or (p.path.startswith('/api/community/polls/') and p.path.count('/')==4):
   poll_id=p.path.rsplit('/',1)[-1] if p.path!='/api/community/polls' else ''
   with connect() as c:
    if p.path=='/api/community/polls':
     polls=[dict(r) for r in c.execute('SELECT p.*,u.username FROM community_polls p JOIN users u ON u.id=p.user_id ORDER BY p.created_at DESC LIMIT 50')]
    else:
     polls=[dict(r) for r in c.execute('SELECT p.*,u.username FROM community_polls p JOIN users u ON u.id=p.user_id WHERE p.id=?',(poll_id,))]
    viewer=user_principal(self.user_token()) if self.user_token() else None
    result=poll_results(c,polls,viewer)
   return self.send_json({'items':result,'count':len(result)})
  if p.path.startswith('/api/community/players/') and p.path.endswith('/ratings'):
   player_id=urllib.parse.unquote(p.path.split('/')[-2])
   with connect() as c:
    rows=[dict(r) for r in c.execute('SELECT r.rating,r.updated_at,u.username FROM community_player_ratings r JOIN users u ON u.id=r.user_id WHERE r.player_id=? ORDER BY r.updated_at DESC LIMIT 100',(player_id,))]
   return self.send_json({'player_id':player_id,'ratings':rows,'count':len(rows),'average':round(sum(x['rating'] for x in rows)/len(rows),2) if rows else None,'note':'Fan ratings are subjective community opinions, not official player performance scores.'})
  if p.path=='/api/stream':return self.stream()
  # Audit cycle 79: clean deep links to the SPA's hash-routed sections
  # (/transfers, /about, ...) used to fall through to
  # SimpleHTTPRequestHandler and die with a bare Python "Error response"
  # 404. Redirect exactly the twelve known section slugs (app.js
  # PAGE_SECTIONS) to their hash route, so a shared or typed clean URL
  # opens the right section instead of an unbranded error page. 302,
  # not 301: the mapping is a routing shim, not a permanent URL move.
  # Anything else keeps the plain 404 -- unknown paths must never
  # return 200. Query strings are dropped: sections take no query.
  _section=p.path[1:] if p.path.startswith('/') else p.path
  if _section.endswith('/'): _section=_section[:-1]
  if _section in ('home','matches','leagues','news','transfers','calendar','directory','predictions','scouting','community','fan','about'):
   self.send_response(302); self.send_header('Location','/#'+_section)
   self.send_header('Content-Length','0'); self.end_headers(); return
  return super().do_GET()
 def do_POST(self):
  parsed=urllib.parse.urlparse(self.path); p=parsed.path
  if p.startswith('/api/v1/') and not getattr(self,'_v1_compat',False):
   try:data=self.body()
   except ValueError as e:return self.send_json({'error':str(e)},400)
   return dispatch_versioned(self,'POST',parsed,urllib.parse.parse_qs(parsed.query),data)
  if self.enforce_admin_auth(p):return
  try:data=self.body()
  except ValueError as e:return self.send_json({'error':str(e)},400)
  if p.startswith('/pay/test/') and p.endswith('/confirm'):
   # Phase 9 test provider: the hosted page posts the test card here;
   # the outcome is applied through the provider-event path, exactly
   # as a real provider webhook would be handled.
   token=urllib.parse.unquote(p.split('/')[-2])
   if monetization.monetization_mode()!='test' or not monetization.premium_enabled():
    return self.send_json({'error':'not found'},404)
   with connect() as c:sub=monetization.find_checkout(c,token)
   if not sub:return self.send_json({'error':'checkout session not found'},404)
   if sub['status']!='pending':return self.send_json({'error':'checkout session is no longer pending','status':sub['status']},409)
   outcome=monetization.classify_test_card(data.get('card_number'))
   if outcome=='invalid':return self.send_json({'error':'invalid test card: use 4242 4242 4242 4242 (success) or 4000 0000 0000 0002 (declined)'},400)
   event='payment_succeeded' if outcome=='success' else 'payment_failed'
   with connect() as c:ent=monetization.apply_provider_event(c,sub['id'],event,f'test card outcome: {outcome}')
   if outcome=='success':
    return self.send_json({'paid':True,'provider':'test','subscription_id':sub['id'],'premium_until':ent['premium_until']})
   return self.send_json({'paid':False,'provider':'test','subscription_id':sub['id'],'error':'card declined by the test provider'},402)
  if p.startswith('/api/community/'):
   principal=user_principal(self.user_token())
   if not principal:return self.send_json({'error':'sign in to participate in the community'},401)
   uid=principal['id'];now=int(time.time())
   recent=[stamp for stamp in COMMUNITY_RATE.get(uid,[]) if now-stamp<60]
   if len(recent)>=40:return self.send_json({'error':'community rate limit reached; try again shortly'},429)
   recent.append(now);COMMUNITY_RATE[uid]=recent
   if p=='/api/community/chat/messages':
    match_id=str(data.get('match_id') or '').strip();content=str(data.get('content','')).strip()
    if not match_id or not content or len(content)>1000:return self.send_json({'error':'match_id and message content (1-1000 chars) are required'},400)
    with connect() as c:
     if not c.execute('SELECT 1 FROM matches WHERE id=?',(match_id,)).fetchone():return self.send_json({'error':'match not found'},404)
     message_id='chat_'+secrets.token_urlsafe(12);c.execute('INSERT INTO community_chat_messages VALUES(?,?,?,?,?)',(message_id,match_id,uid,content,now))
     c.execute("INSERT INTO notifications(id,user_id,category,title,body,match_id,event_id,created_at) SELECT ?,f.follower_id,'chat','New match chat message','A followed fan posted in match chat',?,?,? FROM community_follows f WHERE f.followed_id=? AND f.follower_id<>?",('ntf_'+secrets.token_urlsafe(10),match_id,message_id,now,uid,uid))
    publish_stream_change('community_chat')
    return self.send_json({'created':True,'id':message_id,'created_at':now},201)
   if p=='/api/community/reports':
    target_type=str(data.get('target_type','')).strip();target_id=str(data.get('target_id','')).strip();reason=str(data.get('reason','')).strip();details=str(data.get('details','')).strip()
    if target_type not in {'post','comment','chat_message','user'} or not target_id or reason not in {'spam','harassment','hate','impersonation','misinformation','other'} or len(details)>1000:return self.send_json({'error':'valid target, reason and details are required'},400)
    with connect() as c:
     table={'post':'community_posts','comment':'community_comments','chat_message':'community_chat_messages','user':'users'}[target_type]
     if not c.execute('SELECT 1 FROM '+table+' WHERE id=?',(target_id,)).fetchone():return self.send_json({'error':'report target not found'},404)
     duplicate=c.execute("SELECT 1 FROM community_reports WHERE reporter_id=? AND target_type=? AND target_id=? AND status='pending'",(uid,target_type,target_id)).fetchone()
     if duplicate:return self.send_json({'error':'you already reported this item'},409)
     rid='report_'+secrets.token_urlsafe(12);c.execute('INSERT INTO community_reports(id,reporter_id,target_type,target_id,reason,details,created_at) VALUES(?,?,?,?,?,?,?)',(rid,uid,target_type,target_id,reason,details,now))
    return self.send_json({'created':True,'report_id':rid},201)
   if p in {'/api/community/block','/api/community/unblock','/api/community/mute','/api/community/unmute'}:
    target=str(data.get('user_id') or '').strip()
    if not target and data.get('username'):
     with connect() as c:r=c.execute('SELECT id FROM users WHERE username=? COLLATE NOCASE',(str(data['username']).strip(),)).fetchone()
     target=r['id'] if r else ''
    if not target or target==uid:return self.send_json({'error':'valid other user is required'},400)
    with connect() as c:
     if not c.execute('SELECT 1 FROM users WHERE id=? AND active=1',(target,)).fetchone():return self.send_json({'error':'user not found'},404)
     if p.endswith('/block'):c.execute('INSERT OR IGNORE INTO community_blocks VALUES(?,?,?)',(uid,target,now));active=True
     elif p.endswith('/unblock'):c.execute('DELETE FROM community_blocks WHERE blocker_id=? AND blocked_id=?',(uid,target));active=False
     elif p.endswith('/mute'):c.execute('INSERT OR IGNORE INTO community_mutes VALUES(?,?,?)',(uid,target,now));active=True
     else:c.execute('DELETE FROM community_mutes WHERE muter_id=? AND muted_id=?',(uid,target));active=False
    return self.send_json({'active':active,'user_id':target,'action':p.rsplit('/',1)[-1]})
   if p=='/api/community/posts':
    content=str(data.get('content','')).strip();team_id=str(data.get('team_id') or '').strip() or None;match_id=str(data.get('match_id') or '').strip() or None
    if not content or len(content)>2000:return self.send_json({'error':'post content must be 1-2000 characters'},400)
    with connect() as c:
     if team_id and not c.execute('SELECT 1 FROM teams WHERE id=?',(team_id,)).fetchone():return self.send_json({'error':'team not found'},404)
     if match_id and not c.execute('SELECT 1 FROM matches WHERE id=?',(match_id,)).fetchone():return self.send_json({'error':'match not found'},404)
     post_id='post_'+secrets.token_urlsafe(12);c.execute('INSERT INTO community_posts VALUES(?,?,?,?,?,?)',(post_id,uid,team_id,match_id,content,now))
    return self.send_json({'created':True,'id':post_id},201)
   if p.startswith('/api/community/posts/') and p.endswith('/comments'):
    post_id=urllib.parse.unquote(p.split('/')[-2]);content=str(data.get('content','')).strip()
    if not content or len(content)>1000:return self.send_json({'error':'comment must be 1-1000 characters'},400)
    with connect() as c:
     if not c.execute('SELECT 1 FROM community_posts WHERE id=?',(post_id,)).fetchone():return self.send_json({'error':'post not found'},404)
     comment_id='comment_'+secrets.token_urlsafe(12);c.execute('INSERT INTO community_comments VALUES(?,?,?,?,?)',(comment_id,post_id,uid,content,now)); owner=c.execute('SELECT user_id FROM community_posts WHERE id=?',(post_id,)).fetchone()['user_id']; c.execute('INSERT INTO notifications(id,user_id,category,title,body,created_at) VALUES(?,?,?,?,?,?)',('ntf_'+secrets.token_urlsafe(10),owner,'comment','New comment',principal['username']+' commented on your post',now))
    return self.send_json({'created':True,'id':comment_id},201)
   if p.startswith('/api/community/posts/') and p.endswith('/react'):
    post_id=urllib.parse.unquote(p.split('/')[-2]);reaction=str(data.get('reaction','')).strip().lower()
    if reaction not in {'love','fire','football','clap'}:return self.send_json({'error':'reaction must be love, fire, football or clap'},400)
    with connect() as c:
     if not c.execute('SELECT 1 FROM community_posts WHERE id=?',(post_id,)).fetchone():return self.send_json({'error':'post not found'},404)
     existing=c.execute('SELECT reaction FROM community_reactions WHERE post_id=? AND user_id=?',(post_id,uid)).fetchone()
     if existing and existing['reaction']==reaction:
      c.execute('DELETE FROM community_reactions WHERE post_id=? AND user_id=?',(post_id,uid));selected=None
     else:
      c.execute('INSERT INTO community_reactions VALUES(?,?,?,?) ON CONFLICT(post_id,user_id) DO UPDATE SET reaction=excluded.reaction,created_at=excluded.created_at',(post_id,uid,reaction,now));selected=reaction; owner=c.execute('SELECT user_id FROM community_posts WHERE id=?',(post_id,)).fetchone()['user_id']; c.execute('INSERT INTO notifications(id,user_id,category,title,body,created_at) VALUES(?,?,?,?,?,?)',('ntf_'+secrets.token_urlsafe(10),owner,'reaction','New post reaction',principal['username']+' reacted to your post',now))
     counts={r['reaction']:r['n'] for r in c.execute('SELECT reaction,COUNT(*) n FROM community_reactions WHERE post_id=? GROUP BY reaction',(post_id,))}
    return self.send_json({'reaction':selected,'counts':counts})
   if p.startswith('/api/community/posts/') and p.endswith('/like'):
    post_id=urllib.parse.unquote(p.split('/')[-2])
    with connect() as c:
     if not c.execute('SELECT 1 FROM community_posts WHERE id=?',(post_id,)).fetchone():return self.send_json({'error':'post not found'},404)
     exists=c.execute('SELECT 1 FROM community_likes WHERE post_id=? AND user_id=?',(post_id,uid)).fetchone()
     if exists:c.execute('DELETE FROM community_likes WHERE post_id=? AND user_id=?',(post_id,uid));liked=False
     else:c.execute('INSERT INTO community_likes VALUES(?,?,?)',(post_id,uid,now));liked=True
     count=c.execute('SELECT COUNT(*) FROM community_likes WHERE post_id=?',(post_id,)).fetchone()[0]
    return self.send_json({'liked':liked,'likes':count})
   if p in {'/api/community/follow','/api/community/unfollow'}:
    target=str(data.get('user_id') or '').strip()
    if not target and data.get('username'):
     with connect() as c:row=c.execute('SELECT id FROM users WHERE username=? COLLATE NOCASE',(str(data['username']).strip(),)).fetchone()
     target=row['id'] if row else ''
    if not target:return self.send_json({'error':'target user not found'},404)
    if target==uid:return self.send_json({'error':'you cannot follow yourself'},400)
    with connect() as c:
     if not c.execute('SELECT 1 FROM users WHERE id=? AND active=1',(target,)).fetchone():return self.send_json({'error':'target user not found'},404)
     if p.endswith('/follow'):c.execute('INSERT OR IGNORE INTO community_follows VALUES(?,?,?)',(uid,target,now));following=True; c.execute('INSERT INTO notifications(id,user_id,category,title,body,created_at) VALUES(?,?,?,?,?,?)',('ntf_'+secrets.token_urlsafe(10),target,'follow','New follower',principal['username']+' started following you',now))
     else:c.execute('DELETE FROM community_follows WHERE follower_id=? AND followed_id=?',(uid,target));following=False
    return self.send_json({'following':following,'user_id':target})
   if p=='/api/community/polls':
    question=str(data.get('question','')).strip();options=data.get('options')
    if not question or len(question)>240:return self.send_json({'error':'poll question must be 1-240 characters'},400)
    if not isinstance(options,list) or not 2<=len(options)<=6:return self.send_json({'error':'poll must have 2-6 options'},400)
    options=[str(x).strip() for x in options]
    if any(not x or len(x)>80 for x in options) or len({x.casefold() for x in options})!=len(options):return self.send_json({'error':'poll options must be unique non-empty values up to 80 characters'},400)
    team_id=str(data.get('team_id') or '').strip() or None;match_id=str(data.get('match_id') or '').strip() or None
    with connect() as c:
     if team_id and not c.execute('SELECT 1 FROM teams WHERE id=?',(team_id,)).fetchone():return self.send_json({'error':'team not found'},404)
     if match_id and not c.execute('SELECT 1 FROM matches WHERE id=?',(match_id,)).fetchone():return self.send_json({'error':'match not found'},404)
     poll_id='poll_'+secrets.token_urlsafe(12);c.execute('INSERT INTO community_polls VALUES(?,?,?,?,?,?,?)',(poll_id,uid,question,json.dumps(options,ensure_ascii=False),team_id,match_id,now))
    return self.send_json({'created':True,'id':poll_id},201)
   if p.startswith('/api/community/polls/') and p.endswith('/vote'):
    poll_id=urllib.parse.unquote(p.split('/')[-2]);idx=data.get('option_index')
    if type(idx) is not int:return self.send_json({'error':'option_index must be an integer'},400)
    with connect() as c:
     poll=c.execute('SELECT options_json FROM community_polls WHERE id=?',(poll_id,)).fetchone()
     if not poll:return self.send_json({'error':'poll not found'},404)
     options=json.loads(poll['options_json'])
     if idx<0 or idx>=len(options):return self.send_json({'error':'option_index is out of range'},400)
     c.execute('INSERT INTO community_votes VALUES(?,?,?,?) ON CONFLICT(poll_id,user_id) DO UPDATE SET option_index=excluded.option_index,created_at=excluded.created_at',(poll_id,uid,idx,now))
     counts=[0]*len(options)
     for row in c.execute('SELECT option_index,COUNT(*) n FROM community_votes WHERE poll_id=? GROUP BY option_index',(poll_id,)):
      counts[row['option_index']]=row['n']
    return self.send_json({'saved':True,'counts':counts,'total_votes':sum(counts)})
   if p=='/api/community/ratings':
    player_id=str(data.get('player_id','')).strip();rating=data.get('rating')
    if not player_id or type(rating) is not int or not 1<=rating<=10:return self.send_json({'error':'player_id and integer rating from 1 to 10 are required'},400)
    exists=CanonicalStore(CANONICAL_DB).get_entity('player',player_id)
    if not exists:return self.send_json({'error':'canonical player not found'},404)
    with connect() as c:c.execute('INSERT INTO community_player_ratings VALUES(?,?,?,?,?) ON CONFLICT(player_id,user_id) DO UPDATE SET rating=excluded.rating,updated_at=excluded.updated_at',(player_id,uid,rating,now,now))
    return self.send_json({'saved':True,'player_id':player_id,'rating':rating})
   return self.send_json({'error':'unknown community action'},404)
  if p=='/api/admin/community/moderate':
   if not self.authorized_for(p) or self.principal()['role'] not in {'admin','reviewer'}:return self.send_json({'error':'unauthorized'},401)
   action=str(data.get('action','')).strip();target_type=str(data.get('target_type','')).strip();target_id=str(data.get('target_id','')).strip();reason=str(data.get('reason','')).strip()[:500]
   if action not in {'hide','restore','dismiss_report','suspend_user','restore_user'} or target_type not in {'post','comment','chat_message','user','report'} or not target_id:return self.send_json({'error':'invalid moderation action or target'},400)
   moderator=self.principal()['username'];now=int(time.time())
   with connect() as c:
    if action in {'hide','restore'}:
     if target_type not in {'post','comment','chat_message'}:return self.send_json({'error':'hide/restore requires post, comment or chat_message'},400)
     table={'post':'community_posts','comment':'community_comments','chat_message':'community_chat_messages'}[target_type]
     if not c.execute('SELECT 1 FROM '+table+' WHERE id=?',(target_id,)).fetchone():return self.send_json({'error':'content not found'},404)
     if action=='hide':c.execute('INSERT INTO community_hidden_content VALUES(?,?,?,?,?) ON CONFLICT(target_type,target_id) DO UPDATE SET hidden_by=excluded.hidden_by,reason=excluded.reason,created_at=excluded.created_at',(target_type,target_id,moderator,reason,now))
     if action=='hide':c.execute("UPDATE community_reports SET status='reviewed',reviewed_at=?,reviewed_by=? WHERE target_type=? AND target_id=? AND status='pending'",(now,moderator,target_type,target_id))
     else:c.execute('DELETE FROM community_hidden_content WHERE target_type=? AND target_id=?',(target_type,target_id))
    elif action=='dismiss_report':
     if target_type!='report':return self.send_json({'error':'dismiss_report requires report target'},400)
     cur=c.execute("UPDATE community_reports SET status='dismissed',reviewed_at=?,reviewed_by=? WHERE id=? AND status='pending'",(now,moderator,target_id))
     if not cur.rowcount:return self.send_json({'error':'pending report not found'},404)
    else:
     if target_type!='user':return self.send_json({'error':'user action requires user target'},400)
     active=0 if action=='suspend_user' else 1
     cur=c.execute('UPDATE users SET active=? WHERE id=?',(active,target_id))
     if not cur.rowcount:return self.send_json({'error':'user not found'},404)
     if not active:
      for token,value in list(USER_TOKENS.items()):
       if value.get('id')==target_id:USER_TOKENS.pop(token,None)
     c.execute("UPDATE community_reports SET status='reviewed',reviewed_at=?,reviewed_by=? WHERE target_type='user' AND target_id=? AND status='pending'",(now,moderator,target_id))
    c.execute('INSERT INTO community_moderation_log(moderator,action,target_type,target_id,details,created_at) VALUES(?,?,?,?,?,?)',(moderator,action,target_type,target_id,reason,now))
    c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('community_moderation',moderator,now,json.dumps({'action':action,'target_type':target_type,'target_id':target_id,'reason':reason})))
   publish_stream_change('community_moderation')
   return self.send_json({'applied':True,'action':action,'target_type':target_type,'target_id':target_id})
  if p=='/api/admin/hub/transfers':
   if not self.authorized_for(p):return self.send_json({'error':'unauthorized'},401)
   try:
    transfer_id=GlobalDataHub(CANONICAL_DB).record_transfer(data)
    with connect() as c:c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('hub_transfer_upsert',self.principal()['username'],int(time.time()),json.dumps({'transfer_id':transfer_id,'source':data.get('source')})))
    return self.send_json({'saved':True,'transfer_id':transfer_id},201)
   except ValueError as exc:return self.send_json({'error':str(exc)},400)
  if p=='/api/auth/register':
   ip=self.client_address[0]
   if not APP_CACHE.allow('registration:'+ip,limit=20,window=300):
    return self.send_json({'error':'registration rate limit reached; try again later'},429)
   username=str(data.get('username','')).strip(); email=str(data.get('email','')).strip().lower(); password=str(data.get('password',''))
   if len(username)<3 or len(username)>32 or not all(ch.isalnum() or ch in '._-' for ch in username):return self.send_json({'error':'username must be 3-32 letters, numbers, dots, underscores or hyphens'},400)
   if not valid_email(email):return self.send_json({'error':'a valid email address is required'},400)
   if len(password)<10 or len(password)>256:return self.send_json({'error':'password must be at least 10 characters'},400)
   user_id='usr_'+secrets.token_urlsafe(12)
   try:
    with connect() as c:
     c.execute('INSERT INTO users(id,username,email,password_hash,created_at) VALUES(?,?,?,?,?)',(user_id,username,email,hash_user_password(password),int(time.time())))
     c.execute('INSERT INTO notification_preferences(user_id) VALUES(?)',(user_id,))
   except sqlite3.IntegrityError:return self.send_json({'error':'username or email is already registered'},409)
   token=secrets.token_urlsafe(40); USER_TOKENS[token]={'id':user_id,'username':username,'email':email,'expires_at':time.time()+8*3600}
   return self.send_json({'token':token,'user':{'id':user_id,'username':username,'email':email},'expires_in':28800},201)
  if p=='/api/auth/login':
   ip=self.client_address[0]; now=time.time(); attempts=[t for t in USER_FAILURES.get(ip,[]) if now-t<300]; USER_FAILURES[ip]=attempts
   if len(attempts)>=8:return self.send_json({'error':'too many attempts; try again in five minutes'},429)
   # 'identity' is the canonical field (username or email); 'username' and
   # 'email' are accepted as aliases so API consumers are not locked out by
   # field naming (Iteration 51 audit fix; the web form sends 'identity').
   identity=str(data.get('identity') or data.get('username') or data.get('email') or '').strip(); password=str(data.get('password',''))
   with connect() as c:row=c.execute('SELECT id,username,email,password_hash,active FROM users WHERE username=? COLLATE NOCASE OR email=? COLLATE NOCASE',(identity,identity)).fetchone()
   if not row or not row['active'] or not verify_password(password,row['password_hash']):
    attempts.append(now);USER_FAILURES[ip]=attempts
    if not APP_CACHE.allow('login:user:'+ip,limit=8,window=300):return self.send_json({'error':'too many attempts; try again in five minutes'},429)
    return self.send_json({'error':'invalid credentials'},401)
   USER_FAILURES.pop(ip,None);APP_CACHE.reset_limit('login:user:'+ip);token=secrets.token_urlsafe(40);USER_TOKENS[token]={'id':row['id'],'username':row['username'],'email':row['email'],'expires_at':now+8*3600}
   return self.send_json({'token':token,'user':{'id':row['id'],'username':row['username'],'email':row['email']},'expires_in':28800})
  if p.startswith('/api/auth/') or p.startswith('/api/favorites') or p.startswith('/api/notifications') or p.startswith('/api/premium/') or p in {'/api/notification-preferences','/api/push/subscribe','/api/push/unsubscribe'}:
   principal=user_principal(self.user_token())
   if not principal:return self.send_json({'error':'unauthorized'},401)
   if p=='/api/premium/checkout':
    reason=monetization.checkout_block_reason()
    if reason=='premium_not_enabled':return self.send_json({'error':'premium is not enabled'},404)
    if reason:return self.send_json({'error':'checkout is unavailable','reason':reason},503)
    with connect() as c:result=monetization.start_checkout(c,principal['id'])
    return self.send_json(result,200 if result.get('already_active') else 201)
   if p=='/api/premium/cancel':
    if not monetization.premium_enabled():return self.send_json({'error':'premium is not enabled'},404)
    # Test mode ends the entitlement immediately so the whole lifecycle
    # is observable; production semantics would end it at period end.
    immediate=monetization.monetization_mode()=='test'
    with connect() as c:ent=monetization.cancel_subscription(c,principal['id'],immediate=immediate)
    return self.send_json({'cancelled':True,'immediate':immediate,'premium':ent['premium'],'premium_until':ent['premium_until'],'subscription':ent['subscription']})
   if p=='/api/auth/logout':
    USER_TOKENS.pop(self.user_token(),None);return self.send_json({'logged_out':True})
   if p=='/api/favorites':
    entity_type=str(data.get('entity_type',''));entity_id=str(data.get('entity_id','')).strip()
    if entity_type not in {'team','league'} or not entity_id:return self.send_json({'error':'entity_type must be team or league and entity_id is required'},400)
    table='teams' if entity_type=='team' else 'leagues'
    with connect() as c:
     if not c.execute(f'SELECT 1 FROM {table} WHERE id=?',(entity_id,)).fetchone():return self.send_json({'error':'favorite target not found'},404)
     c.execute('INSERT OR IGNORE INTO favorites(user_id,entity_type,entity_id,created_at) VALUES(?,?,?,?)',(principal['id'],entity_type,entity_id,int(time.time())))
    return self.send_json({'saved':True,'entity_type':entity_type,'entity_id':entity_id},201)
   if p=='/api/favorites/remove':
    entity_type=str(data.get('entity_type',''));entity_id=str(data.get('entity_id',''))
    with connect() as c:cur=c.execute('DELETE FROM favorites WHERE user_id=? AND entity_type=? AND entity_id=?',(principal['id'],entity_type,entity_id))
    return self.send_json({'removed':bool(cur.rowcount)})
   if p=='/api/notifications/read':
    ids=data.get('ids');now=int(time.time())
    with connect() as c:
     if ids=='all':cur=c.execute('UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL',(now,principal['id']))
     elif isinstance(ids,list) and ids and len(ids)<=100:
      placeholders=','.join('?' for _ in ids);cur=c.execute(f'UPDATE notifications SET read_at=? WHERE user_id=? AND id IN ({placeholders})',(now,principal['id'],*map(str,ids)))
     else:return self.send_json({'error':'ids must be a non-empty list (max 100) or all'},400)
    return self.send_json({'updated':cur.rowcount})
   if p=='/api/push/subscribe':
    sub=data.get('subscription')
    if not isinstance(sub,dict) or not isinstance(sub.get('keys'),dict):return self.send_json({'error':'subscription with endpoint and keys is required'},400)
    endpoint=str(sub.get('endpoint','')).strip()
    if not endpoint.startswith('https://') or len(endpoint)>2048:return self.send_json({'error':'subscription endpoint must be a valid HTTPS URL'},400)
    keys=sub['keys'];p256dh=str(keys.get('p256dh',''));auth=str(keys.get('auth',''))
    if not p256dh or not auth or len(p256dh)>256 or len(auth)>256:return self.send_json({'error':'subscription keys are invalid'},400)
    now=int(time.time())
    with connect() as c:
     c.execute('INSERT INTO push_subscriptions(user_id,endpoint,subscription_json,created_at,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(endpoint) DO UPDATE SET user_id=excluded.user_id,subscription_json=excluded.subscription_json,updated_at=excluded.updated_at',(principal['id'],endpoint,json.dumps(sub),now,now))
    return self.send_json({'saved':True,'vapid_configured':push_delivery.vapid_configured(),'delivery_ready':push_delivery.vapid_configured()},201)
   if p=='/api/push/unsubscribe':
    endpoint=str(data.get('endpoint','')).strip()
    if not endpoint:return self.send_json({'error':'endpoint is required'},400)
    with connect() as c:cur=c.execute('DELETE FROM push_subscriptions WHERE user_id=? AND endpoint=?',(principal['id'],endpoint))
    return self.send_json({'removed':bool(cur.rowcount)})
   if p=='/api/notification-preferences':
    allowed={'goals','red_cards','kickoff','full_time'}
    if not data or set(data)-allowed or any(type(v) is not bool for v in data.values()):return self.send_json({'error':'provide boolean values for goals, red_cards, kickoff or full_time'},400)
    with connect() as c:
     current=dict(c.execute('SELECT goals,red_cards,kickoff,full_time FROM notification_preferences WHERE user_id=?',(principal['id'],)).fetchone())
     current.update({k:int(v) for k,v in data.items()})
     c.execute('INSERT INTO notification_preferences(user_id,goals,red_cards,kickoff,full_time) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET goals=excluded.goals,red_cards=excluded.red_cards,kickoff=excluded.kickoff,full_time=excluded.full_time',(principal['id'],current['goals'],current['red_cards'],current['kickoff'],current['full_time']))
    return self.send_json({'saved':True,'preferences':current})
  if p=='/api/admin/login':
   ip=self.client_address[0]; now=time.time(); attempts=[t for t in FAILURES.get(ip,[]) if now-t<300]; FAILURES[ip]=attempts
   if len(attempts)>=8:return self.send_json({'error':'too many attempts; try again in five minutes'},429)
   username=str(data.get('username','')); password=str(data.get('password',''))
   account=ADMIN_ACCOUNTS.get(username)
   if account is not None and isinstance(account,dict):
    role=str(account.get('role','')); encoded_hash=str(account.get('password_hash',''))
    valid=role in {'admin','editor','reviewer','analyst'} and bool(encoded_hash) and verify_password(password,encoded_hash)
   else:
    role='admin'; encoded_hash=ADMIN_HASH
    valid=username==ADMIN_USER and bool(encoded_hash) and verify_password(password,encoded_hash)
   if not valid:
    attempts.append(now);FAILURES[ip]=attempts
    if not APP_CACHE.allow('login:admin:'+ip,limit=8,window=300):return self.send_json({'error':'too many attempts; try again in five minutes'},429)
    return self.send_json({'error':'invalid credentials or secure account hash not configured'},401)
   APP_CACHE.reset_limit('login:admin:'+ip);token=secrets.token_urlsafe(40); TOKENS[token]={'expires_at':now+8*3600,'username':username,'role':role}; return self.send_json({'token':token,'role':role,'expires_in':28800})
  if p.startswith('/api/admin/') and not self.authorized_for(p):return self.send_json({'error':'unauthorized or insufficient role'},403 if self.authorized() else 401)
  if p=='/api/admin/reports/generate' or p.startswith('/api/admin/reports/'):
   # Phase 10 newsroom: generation, editing, publishing and archiving
   # are editorial actions — restricted to admin/editor on top of the
   # generic admin gate (reviewer/analyst keep read access via GET).
   principal=self.principal()
   if not principal or principal['role'] not in {'admin','editor'}:
    return self.send_json({'error':'editorial actions require the admin or editor role'},403)
   actor=principal['username']; now=int(time.time())
   if p=='/api/admin/reports/generate':
    match_id=str(data.get('match_id') or '').strip(); date_str=str(data.get('date') or '').strip()
    if bool(match_id)==bool(date_str):return self.send_json({'error':'provide exactly one of match_id or date'},400)
    store=CanonicalStore(CANONICAL_DB); matches_by_id=self._newsroom_matches()
    with connect() as c:
     if match_id:result=newsroom.generate_for_match(c,store,matches_by_id,match_id,actor)
     else:
      if len(date_str)!=10:return self.send_json({'error':'date must use YYYY-MM-DD format'},400)
      result=newsroom.generate_for_date(c,store,matches_by_id,date_str,actor)
     c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('report_generate',actor,now,json.dumps({'match_id':match_id or None,'date':date_str or None,'outcome':result.get('outcome') or result.get('created')})))
    return self.send_json(result,201 if result.get('outcome')=='created' or result.get('created') else 200)
   parts=p.strip('/').split('/')
   if len(parts)!=5:return self.send_json({'error':'invalid report route'},404)
   report_id=urllib.parse.unquote(parts[3]); action=parts[4]
   if action not in {'edit','publish','archive','verify'}:return self.send_json({'error':'unknown editorial action'},404)
   # The response is sent only AFTER the with-block commits: an editor
   # told "published" must find the report live on the very next read.
   status_code=200; payload=None
   with connect() as c:
    if action=='edit':
     headline=str(data.get('headline') or '').strip(); body_text=str(data.get('body') or '').strip()
     if not headline or len(headline)>300 or not body_text or len(body_text)>20000:
      status_code=400; payload={'error':'headline (1-300 chars) and body (1-20000 chars) are required'}
     else:
      report=newsroom.apply_edit(c,report_id,headline,body_text,actor)
      if not report:status_code=404; payload={'error':'report not found'}
      else:
       c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('report_edit',actor,now,json.dumps({'report_id':report_id,'verification_ok':report['verification'].get('ok')})))
       payload={'item':report}
    elif action=='verify':
     report=newsroom.reverify(c,report_id)
     if not report:status_code=404; payload={'error':'report not found'}
     else:payload={'item':report}
    elif action=='publish':
     report,error=newsroom.publish_report(c,report_id,actor)
     if error=='not_found':status_code=404; payload={'error':'report not found'}
     elif error=='verification_failed':
      status_code=422; payload={'error':'verification_failed','detail':'Report numbers do not trace to the stored source data; fix the text or regenerate before publishing.','verification':report['verification']}
     else:
      c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('report_publish',actor,now,report_id))
      payload={'item':report}
    else:
     report=newsroom.archive_report(c,report_id,actor)
     if not report:status_code=404; payload={'error':'report not found'}
     else:
      c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('report_archive',actor,now,report_id))
      payload={'item':report}
   if action in {'publish','archive'} and status_code==200:APP_CACHE.delete('seo:groups')
   return self.send_json(payload,status_code)
  if p=='/api/admin/matches':
   required=['id','league','home','away','status','kickoff']
   if any(not data.get(k) for k in required):return self.send_json({'error':'required fields: '+', '.join(required)},400)
   data['demo']=True; data.setdefault('home_score',None);data.setdefault('away_score',None);data.setdefault('minute',None);data.setdefault('events',[])
   with connect() as c:
    previous=c.execute('SELECT status FROM matches WHERE id=?',(str(data['id']),)).fetchone()
    save_match(c,data,'admin');create_status_notifications(c,data,previous['status'] if previous else None)
    c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('upsert_match',self.principal()['username'],int(time.time()),str(data['id'])))
   publish_stream_change('match_updated')
   return self.send_json({'saved':True,'item':data},201)
  if p=='/api/admin/integration/identity-review/link':
   required=['source','entity_type','external_id','canonical_entity_id']
   if any(not data.get(k) for k in required):return self.send_json({'error':'required fields: '+', '.join(required)},400)
   if data['entity_type'] not in {'league','team','player'}:return self.send_json({'error':'entity_type must be league, team or player'},400)
   try:
    store=CanonicalStore(CANONICAL_DB)
    link_id=store.link_source(str(data['canonical_entity_id']),str(data['source']),str(data['entity_type']),str(data['external_id']),'reviewed_manual',float(data.get('confidence',1.0)))
    return self.send_json({'linked':True,'link_id':link_id,'method':'reviewed_manual'})
   except (ValueError,TypeError) as exc:return self.send_json({'error':str(exc)},400)
   except Exception as exc:
    from services.api.persistence import PersistenceError
    if isinstance(exc,PersistenceError):return self.send_json({'error':str(exc)},409)
    raise
  if p=='/api/admin/events':
   required=['id','match_id','type','source']
   if any(not data.get(k) for k in required):return self.send_json({'error':'required fields: '+', '.join(required)},400)
   with connect() as c:
    if not c.execute('SELECT 1 FROM matches WHERE id=?',(str(data['match_id']),)).fetchone():return self.send_json({'error':'match not found'},404)
    c.execute('INSERT OR REPLACE INTO events(id,match_id,minute,type,detail,team,player,source) VALUES(?,?,?,?,?,?,?,?)',(str(data['id']),str(data['match_id']),data.get('minute'),str(data['type']),data.get('detail'),data.get('team'),data.get('player'),str(data['source'])))
    c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('upsert_event',self.principal()['username'],int(time.time()),str(data['id'])))
    create_fan_notifications(c,data)
   publish_stream_change('event_updated')
   return self.send_json({'saved':True,'item':data},201)
  if p=='/api/admin/events/delete':
   event_id=str(data.get('id',''))
   if not event_id:return self.send_json({'error':'id is required'},400)
   with connect() as c:
    cur=c.execute('DELETE FROM events WHERE id=?',(event_id,))
    if not cur.rowcount:return self.send_json({'error':'event not found'},404)
    c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('delete_event',self.principal()['username'],int(time.time()),event_id))
   publish_stream_change('event_deleted')
   return self.send_json({'deleted':True,'id':event_id})
  if p=='/api/admin/broadcast/entry':
   if not data.get('league'):return self.send_json({'error':'league is required'},400)
   try:record=BroadcastGuide(BROADCAST_GUIDE_PATH).upsert_entry(data)
   except ValueError as exc:return self.send_json({'error':str(exc)},400)
   with connect() as c:c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('broadcast_entry_upsert',self.principal()['username'],int(time.time()),json.dumps({'league':record['league'],'region':record['region']})))
   return self.send_json({'saved':True,'item':record},201)
  if p=='/api/admin/broadcast/entry/delete':
   if not data.get('league'):return self.send_json({'error':'league is required'},400)
   if not BroadcastGuide(BROADCAST_GUIDE_PATH).delete_entry(str(data['league']),str(data.get('region') or 'MENA')):return self.send_json({'error':'entry not found'},404)
   with connect() as c:c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('broadcast_entry_delete',self.principal()['username'],int(time.time()),str(data['league'])))
   return self.send_json({'deleted':True,'league':data['league']})
  if p=='/api/admin/broadcast/override':
   if not data.get('match_id'):return self.send_json({'error':'match_id is required'},400)
   with connect() as c:
    if not c.execute('SELECT 1 FROM matches WHERE id=?',(str(data['match_id']),)).fetchone():return self.send_json({'error':'match not found'},404)
   try:record=BroadcastGuide(BROADCAST_GUIDE_PATH).upsert_override(data)
   except ValueError as exc:return self.send_json({'error':str(exc)},400)
   with connect() as c:c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('broadcast_override_upsert',self.principal()['username'],int(time.time()),str(data['match_id'])))
   return self.send_json({'saved':True,'item':record},201)
  if p=='/api/admin/broadcast/override/delete':
   if not data.get('match_id'):return self.send_json({'error':'match_id is required'},400)
   if not BroadcastGuide(BROADCAST_GUIDE_PATH).delete_override(str(data['match_id']),str(data.get('region') or 'MENA')):return self.send_json({'error':'override not found'},404)
   with connect() as c:c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('broadcast_override_delete',self.principal()['username'],int(time.time()),str(data['match_id'])))
   return self.send_json({'deleted':True,'match_id':data['match_id']})
  if p=='/api/admin/push/test':
   if not push_delivery.vapid_configured():return self.send_json({'error':'VAPID keys are not configured on this server'},503)
   username=str(data.get('username') or '').strip()
   with connect() as c:
    if username:rows=[dict(r) for r in c.execute('SELECT s.endpoint,s.subscription_json FROM push_subscriptions s JOIN users u ON u.id=s.user_id WHERE u.username=?',(username,))]
    else:rows=[dict(r) for r in c.execute('SELECT endpoint,subscription_json FROM push_subscriptions')]
   results=[]
   for row in rows:
    try:sub=json.loads(row['subscription_json'])
    except ValueError:continue
    result=push_delivery.send_push(sub,{'title':'KOOORA PRO — test alert','body':'Goal alerts are live. This is a delivery test from the admin panel.','tag':'push-test','url':'/'},public_key=os.getenv('VAPID_PUBLIC_KEY',''),private_key=os.getenv('VAPID_PRIVATE_KEY',''),subject=os.getenv('VAPID_SUBJECT','mailto:ops@example.com'))
    results.append({'endpoint':row['endpoint'][:70],'outcome':result['outcome'],'status':result['status'],'detail':result['detail'][:120]})
    if result['outcome']=='gone':
     with connect() as c:c.execute('DELETE FROM push_subscriptions WHERE endpoint=?',(row['endpoint'],))
   with connect() as c:c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('push_test',self.principal()['username'],int(time.time()),json.dumps({'username':username or 'all','sent':len(results)})))
   return self.send_json({'sent':len(results),'results':results})
  if p=='/api/admin/matches/delete':
   match_id=str(data.get('id',''))
   if not match_id:return self.send_json({'error':'id is required'},400)
   with connect() as c:
    c.execute('DELETE FROM events WHERE match_id=?',(match_id,));cur=c.execute('DELETE FROM matches WHERE id=?',(match_id,))
    if not cur.rowcount:return self.send_json({'error':'match not found'},404)
    c.execute('INSERT INTO audit(action,actor,created_at,details) VALUES(?,?,?,?)',('delete_match',self.principal()['username'],int(time.time()),match_id))
   return self.send_json({'deleted':True,'id':match_id})
  if p=='/api/admin/logout':
   TOKENS.pop(self.token(),None);return self.send_json({'logged_out':True})
  return self.send_json({'error':'not found'},404)
 def token(self):return self.headers.get('Authorization','').removeprefix('Bearer ').strip()
 def user_token(self):return self.token()
 def principal(self):
  value=TOKENS.get(self.token())
  if isinstance(value,(int,float)):
   expiry=float(value); principal={'username':ADMIN_USER,'role':'admin'}
  elif isinstance(value,dict):
   expiry=float(value.get('expires_at',0)); principal={'username':str(value.get('username','unknown')),'role':str(value.get('role',''))}
  else:return None
  if expiry<time.time():TOKENS.pop(self.token(),None);return None
  if principal['role'] not in {'admin','editor','reviewer','analyst'}:return None
  return principal
 def authorized(self):return self.principal() is not None
 def authorized_for(self,path_or_path):
  path=urllib.parse.urlparse(path_or_path).path if '://' in path_or_path else path_or_path
  return admin_auth.authorize(path,self.principal())
 def enforce_admin_auth(self,path):
  """Single server-side gate for every admin API request.

  Returns True when the request was answered (401/403) and must not reach a
  handler. Login is the only public admin endpoint. Handlers keep their own
  checks as defence in depth, but no admin route can bypass this gate.
  """
  if not admin_auth.is_admin_path(path) or admin_auth.is_public_admin_path(path):return False
  if not self.principal():
   self.send_json({'error':'authentication required'},401);return True
  if not self.authorized_for(path):
   self.send_json({'error':'insufficient role'},403);return True
  return False
 def matches(self):
  if espn_enabled():
   shared=APP_CACHE.get('provider:espn_matches')
   if isinstance(shared,dict) and isinstance(shared.get('items'),list):return shared['items'],'espn-redis-cache'
   if ESPN_CACHE['items'] is not None:
    if time.time()-ESPN_CACHE['at']<CACHE_TTL:return ESPN_CACHE['items'],'espn-cache'
    _spawn_refresh('espn',_refresh_espn_cache)
    return ESPN_CACHE['items'],'espn-stale-cache'
   # Iteration 53 (boot stale-while-revalidate): a cold process cache
   # must NEVER block a request on a full provider sync while the
   # database already holds matches. Serve the stored catalogue at
   # once and refresh in the background; the synchronous fetch below
   # now runs only when there is nothing stored at all.
   with connect() as c:stored=[json.loads(r['payload']) for r in c.execute('SELECT payload FROM matches ORDER BY kickoff DESC')]
   if stored:
    _spawn_refresh('espn',_refresh_espn_cache)
    return stored,'espn-stored-boot'
   with LOCK:
    if ESPN_CACHE['items'] is not None and time.time()-ESPN_CACHE['at']<CACHE_TTL:return ESPN_CACHE['items'],'espn-cache'
    try:
     _refresh_espn_cache()
     return ESPN_CACHE['items'],'espn'
    except Exception as e:
     ESPN_CACHE['error']=str(e);print('ESPN provider error:',e)
     if ESPN_CACHE['items'] is not None:return ESPN_CACHE['items'],'espn-stale-cache'
   return stored,'espn-fallback-stored'
  if API_KEY:
   shared=APP_CACHE.get('provider:live_matches')
   if isinstance(shared,dict) and isinstance(shared.get('items'),list):return shared['items'],'api-football-redis-cache'
   if PROVIDER_CACHE['items'] is not None:
    if time.time()-PROVIDER_CACHE['at']<CACHE_TTL:return PROVIDER_CACHE['items'],'api-football-cache'
    _spawn_refresh('api-football',_refresh_api_football_cache)
    return PROVIDER_CACHE['items'],'api-football-stale-cache'
   with connect() as c:stored=[json.loads(r['payload']) for r in c.execute('SELECT payload FROM matches ORDER BY kickoff DESC')]
   if stored:
    _spawn_refresh('api-football',_refresh_api_football_cache)
    return stored,'api-football-stored-boot'
   with LOCK:
    if PROVIDER_CACHE['items'] is not None and time.time()-PROVIDER_CACHE['at']<CACHE_TTL:return PROVIDER_CACHE['items'],'api-football-cache'
    try:
     _refresh_api_football_cache()
     return PROVIDER_CACHE['items'],'api-football'
    except Exception as e:
     PROVIDER_CACHE['error']=str(e);print('API-Football provider error:',e)
     if PROVIDER_CACHE['items'] is not None:return PROVIDER_CACHE['items'],'api-football-stale-cache'
  with connect() as c:items=[json.loads(r['payload']) for r in c.execute('SELECT payload FROM matches ORDER BY kickoff DESC')]
  return items,'demo' if not API_KEY else 'stored-cache-fallback'
 def fixture_for_detail(self, match_id):
  """One fixture for a detail/centre/h2h/analytics lookup.

  The live provider window first — then the stored match payload.
  Audit cycle 105 (verified live 2026-12-03): the detail handlers
  resolved the fixture only from the live window, so any stored
  match older than the window (a hub result from four days ago, a
  calendar day, a league page) 404'd although the store holds its
  fixture, events, lineups and statistics and the SEO page renders
  it. The stored payload is the same shape save_match wrote, so the
  centre, h2h and analytics paths below need no other change.
  """
  items,_=self.matches()
  fixture=next((m for m in items if str(m.get('id'))==match_id),None)
  if fixture is not None:return fixture
  with connect() as c:
   row=c.execute('SELECT payload FROM matches WHERE id=?',(match_id,)).fetchone()
  if not row:return None
  try:return json.loads(row['payload'] or '{}')
  except (TypeError,ValueError):return None
 def stream(self):
  # Redis Pub/Sub carries invalidation signals only; snapshots are reloaded
  # from the authoritative database.
  try:
   with STREAM_BUS.listener() as listener:
    self.send_response(200);self.send_header('Content-Type','text/event-stream; charset=utf-8');self.send_header('Cache-Control','no-cache, no-transform');self.send_header('Connection','keep-alive');self.send_header('X-Accel-Buffering','no');self.end_headers()
    last=''
    for _ in range(240):
     items,source=self.matches();items=_enrich_match_logos(items)
     with STREAM_CONDITION: revision=STREAM_REVISION
     payload=json.dumps({'items':items,'source':source,'revision':revision},ensure_ascii=False);digest=hashlib.sha1(payload.encode()).hexdigest()
     if digest!=last:
      self.wfile.write(('event: matches\\ndata: '+payload+'\\n\\n').encode());self.wfile.flush();last=digest
     else:
      self.wfile.write(b': keepalive\\n\\n');self.wfile.flush()
     if listener is not None:
      message=STREAM_BUS.receive(listener,15)
      if STREAM_BUS.backend!='redis':
       listener=None
      if message and message.get('type')=='message':
       continue
     if listener is None:
      with STREAM_CONDITION:
       STREAM_CONDITION.wait_for(lambda: STREAM_REVISION!=revision,timeout=15)
  except (BrokenPipeError,ConnectionResetError):pass
  except RuntimeError as exc:
   try:self.send_json({'error':'stream_coordination_unavailable','detail':type(exc).__name__},503)
   except Exception:pass
 def chat_stream(self,match_id,user_id,after):
  cursor_id=str(after or '0')[:100]
  with connect() as c:
   cursor_row=c.execute('SELECT created_at FROM community_chat_messages WHERE id=? AND match_id=?',(cursor_id,match_id)).fetchone()
  cursor_time=int(cursor_row['created_at']) if cursor_row else 0
  self.send_response(200);self.send_header('Content-Type','text/event-stream; charset=utf-8');self.send_header('Cache-Control','no-cache, no-transform');self.send_header('Connection','keep-alive');self.send_header('X-Accel-Buffering','no');self.end_headers()
  try:
   for _ in range(120):
    with connect() as c:
     blocked={r['blocked_id'] for r in c.execute('SELECT blocked_id FROM community_blocks WHERE blocker_id=? UNION SELECT muted_id AS blocked_id FROM community_mutes WHERE muter_id=? UNION SELECT blocker_id AS blocked_id FROM community_blocks WHERE blocked_id=?',(user_id,user_id,user_id))}
     sql="SELECT m.id,m.match_id,m.user_id,u.username,m.content,m.created_at FROM community_chat_messages m JOIN users u ON u.id=m.user_id LEFT JOIN community_hidden_content h ON h.target_type='chat_message' AND h.target_id=m.id WHERE m.match_id=? AND u.active=1 AND (m.created_at>? OR (m.created_at=? AND m.id>?)) AND h.target_id IS NULL ORDER BY m.created_at,m.id LIMIT 100"
     rows=[dict(r) for r in c.execute(sql,(match_id,cursor_time,cursor_time,cursor_id))]
    rows=[r for r in rows if r['user_id'] not in blocked]
    for row in rows:
     cursor_time=int(row['created_at']);cursor_id=row['id'];payload=json.dumps(row,ensure_ascii=False)
     self.wfile.write(('id: '+cursor_id+'\
event: chat_message\
data: '+payload+'\
\
').encode());self.wfile.flush()
    if not rows:self.wfile.write(b': keepalive\
\
');self.wfile.flush()
    with STREAM_CONDITION:STREAM_CONDITION.wait(timeout=1)
  except (BrokenPipeError,ConnectionResetError):pass
 def log_message(self,fmt,*args):print('%s - %s'%(self.address_string(),fmt%args))
if __name__=='__main__':
 init_db();_start_live_refresh_loop();s=ThreadingHTTPServer(('0.0.0.0',PORT),Handler);s.daemon_threads=True;print(f'KOOORA PRO listening on :{PORT}');s.serve_forever()
