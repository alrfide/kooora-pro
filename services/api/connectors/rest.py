"""Small, dependency-free JSON REST client with bounded retries and pagination.

The connector deliberately does not assume either upstream's route or auth scheme.
Configure the endpoint and optional bearer/API-key header explicitly.
"""
from __future__ import annotations
import json, os, time, urllib.error, urllib.parse, urllib.request
from dataclasses import dataclass
from typing import Any

@dataclass
class RestConfig:
    base_url: str
    path: str
    token: str = ''
    auth_header: str = 'Authorization'
    auth_prefix: str = 'Bearer '
    timeout: float = 8.0
    retries: int = 2
    page_param: str = 'page'
    limit_param: str = 'limit'
    page_size: int = 100
    max_pages: int = 20

    @classmethod
    def from_env(cls, prefix: str) -> 'RestConfig | None':
        base=os.getenv(prefix+'_URL','').strip().rstrip('/')
        if not base:return None
        return cls(base_url=base,path=os.getenv(prefix+'_PATH','/api/fixtures'),
                   token=os.getenv(prefix+'_TOKEN',''),auth_header=os.getenv(prefix+'_AUTH_HEADER','Authorization'),
                   auth_prefix=os.getenv(prefix+'_AUTH_PREFIX','Bearer '),
                   timeout=float(os.getenv(prefix+'_TIMEOUT','8')),retries=int(os.getenv(prefix+'_RETRIES','2')),
                   page_size=int(os.getenv(prefix+'_PAGE_SIZE','100')),max_pages=int(os.getenv(prefix+'_MAX_PAGES','20')))

class UpstreamError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message); self.status=status

class JsonRestClient:
    RETRYABLE={408,425,429,500,502,503,504}
    def __init__(self, config: RestConfig): self.config=config
    def _request(self, page: int | None = None) -> Any:
        cfg=self.config
        url=cfg.base_url+'/'+cfg.path.lstrip('/')
        if page is not None:
            parts=urllib.parse.urlsplit(url); query=urllib.parse.parse_qsl(parts.query,keep_blank_values=True)
            query.extend([(cfg.page_param,str(page)),(cfg.limit_param,str(cfg.page_size))])
            url=urllib.parse.urlunsplit((parts.scheme,parts.netloc,parts.path,urllib.parse.urlencode(query),parts.fragment))
        headers={'Accept':'application/json','User-Agent':'KOOORA-PRO/1.0'}
        if cfg.token:headers[cfg.auth_header]=cfg.auth_prefix+cfg.token
        last=None
        for attempt in range(max(0,cfg.retries)+1):
            try:
                req=urllib.request.Request(url,headers=headers,method='GET')
                with urllib.request.urlopen(req,timeout=cfg.timeout) as response:
                    raw=response.read(5*1024*1024+1)
                    if len(raw)>5*1024*1024:raise UpstreamError('upstream response exceeds 5 MiB')
                    try:return json.loads(raw.decode('utf-8'))
                    except (UnicodeDecodeError,json.JSONDecodeError) as exc:raise UpstreamError('upstream returned invalid JSON') from exc
            except urllib.error.HTTPError as exc:
                last=UpstreamError(f'upstream HTTP {exc.code}',exc.code)
                if exc.code not in self.RETRYABLE or attempt>=cfg.retries:raise last
            except (urllib.error.URLError,TimeoutError,OSError) as exc:
                last=UpstreamError(f'upstream request failed: {exc}')
                if attempt>=cfg.retries:raise last
            time.sleep(min(.15*(2**attempt),1.0))
        raise last or UpstreamError('upstream request failed')
    @staticmethod
    def _items(payload: Any) -> tuple[list, bool]:
        if isinstance(payload,list):return payload, len(payload)>0
        if not isinstance(payload,dict):raise UpstreamError('upstream JSON must be an object or array')
        for key in ('items','results','response','fixtures','data'):
            value=payload.get(key)
            if isinstance(value,list):return value,len(value)>0
            if isinstance(value,dict):
                for nested in ('items','results','fixtures'):
                    if isinstance(value.get(nested),list):return value[nested],len(value[nested])>0
        raise UpstreamError('no fixture list found; configure an endpoint returning items/results/response/fixtures/data')
    def test_connection(self) -> dict[str, Any]:
        """Perform a bounded, read-only probe and report validated fixture count."""
        payload = self._request(1)
        items, _ = self._items(payload)
        if any(not isinstance(item, dict) for item in items):
            raise UpstreamError('fixture collection contains non-object records')
        return {"ok": True, "records_on_first_page": len(items), "endpoint": self.config.path}

    def fetch_all(self) -> list[dict]:
        first=self._request(1); items,has_more=self._items(first)
        if not isinstance(items,list):raise UpstreamError('fixture collection is invalid')
        out=list(items)
        # Paginate only when the server signals another page, or a full page was returned.
        meta=first.get('pagination',{}) if isinstance(first,dict) else {}
        pages=meta.get('pages') or meta.get('total_pages') if isinstance(meta,dict) else None
        for page in range(2,min(self.config.max_pages,int(pages) if pages else self.config.max_pages)+1):
            if not pages and len(items)<self.config.page_size:break
            payload=self._request(page); batch,more=self._items(payload);out.extend(batch)
            if not more or len(batch)<self.config.page_size:break
        return [x for x in out if isinstance(x,dict)]

def configured_sources() -> dict[str, JsonRestClient | None]:
    return {name:JsonRestClient(cfg) if cfg else None for name,prefix in [('open-matchroom','OPENMATCHROOM'),('football-portal','FOOTBALL_PORTAL')] for cfg in [RestConfig.from_env(prefix)]}
