# REST connectors

`JsonRestClient` is a transport layer, not a claim that an upstream is reachable.
Configure a base URL and the exact fixture route. Supported response envelopes are
`[ ... ]` or an object with a list under `items`, `results`, `response`, `fixtures`,
or `data` (nested `items`/`results`/`fixtures` is also accepted).

Retries are bounded and limited to network failures and HTTP 408/425/429/5xx.
Authentication is opt-in and header/prefix configurable. Responses are capped at
5 MiB, pagination at `max_pages`, and the pull script writes review exports only.
