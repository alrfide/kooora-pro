"""Phase 10: machine-checkable SEO and i18n contracts.

This module verifies the *shipped* artifacts without a browser or third-party
packages:

* the SPA shell (``apps/web/index.html``) carries the search-consent tag,
  canonical/OG/Twitter metadata and a resolvable locale root;
* the 16-locale catalogue in ``apps/web/app.js`` covers every ``data-i`` key
  used by the shell, has a display name for every advertised language and
  keeps Arabic as the RTL locale;
* server-rendered deep pages carry valid JSON-LD, canonical and noindex
  signals where required;
* the sitemap index/urlsets and ``robots.txt`` obey the protocol and the
  platform's disallow policy.

Every check returns a list of human-readable issue strings; an empty list is
a pass. Nothing here mutates state or performs a network call.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Any

PLACEHOLDER_HOST = "kooora.example.com"
SITEMAP_LIMIT = 50_000
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
SITEMAP_KINDS = ("main", "matches", "teams", "players", "leagues")
ROBOTS_DISALLOWS = ("/api/admin/", "/api/auth/", "/api/account/", "/metrics")

SHELL_REQUIRED = (
    ("title", r"<title>\s*\S"),
    ("meta description", r'<meta\s+name="description"\s+content="[^"]+"'),
    ("canonical link", r'<link\s+rel="canonical"\s+href="https?://[^"]+"'),
    ("og:type", r'<meta\s+property="og:type"\s+content="[^"]+"'),
    ("og:site_name", r'<meta\s+property="og:site_name"\s+content="[^"]+"'),
    ("og:title", r'<meta\s+property="og:title"\s+content="[^"]+"'),
    ("og:description", r'<meta\s+property="og:description"\s+content="[^"]+"'),
    ("og:url", r'<meta\s+property="og:url"\s+content="https?://[^"]+"'),
    ("og:image", r'<meta\s+property="og:image"\s+content="https?://[^"]+"'),
    ("og:locale", r'<meta\s+property="og:locale"\s+content="[^"]+"'),
    ("twitter:card", r'<meta\s+name="twitter:card"\s+content="[^"]+"'),
    ("Search Console tag", r'<meta\s+name="google-site-verification"\s+content="[^"]+"'),
    ("manifest", r'<link\s+rel="manifest"\s+href="/manifest\.webmanifest"'),
    ("icon", r'<link\s+rel="icon"\s+href="/icons/[^"]+"'),
)
RENDERED_REQUIRED = (
    ("doctype", r"<!DOCTYPE html>"),
    ("arabic RTL root", r'<html\s+lang="ar"\s+dir="rtl">'),
    ("charset", r'<meta\s+charset="utf-8">'),
    ("viewport", r'<meta\s+name="viewport"'),
    ("title", r"<title>\s*\S"),
    ("meta description", r'<meta\s+name="description"\s+content="[^"]+"'),
    ("og:type", r'<meta\s+property="og:type"'),
    ("og:title", r'<meta\s+property="og:title"'),
    ("og:description", r'<meta\s+property="og:description"'),
    ("twitter:card", r'<meta\s+name="twitter:card"'),
    ("skip link", r'class="skip-link"'),
    ("main landmark", r'<main\s+id="main">'),
)


def _missing(html: str, checks: tuple[tuple[str, str], ...]) -> list[str]:
    return [label for label, pattern in checks
            if not re.search(pattern, html, re.IGNORECASE)]


def _placeholder_issue(html: str, strict: bool, label: str) -> list[str]:
    return [f"{label} still uses the {PLACEHOLDER_HOST} placeholder"
            if strict and PLACEHOLDER_HOST in html else None]


def verify_shell(html: str, *, strict: bool = False) -> list[str]:
    """Check the SPA shell served at ``/`` (template or post-rewrite)."""
    issues = [f"shell is missing {label}" for label in _missing(html, SHELL_REQUIRED)]
    if not re.search(r'<html\s+lang="en"\s+dir="ltr">', html, re.IGNORECASE):
        issues.append('shell must declare lang="en" dir="ltr"')
    if not re.search(r'<script\s+src="/app\.js"\s+defer></script>', html, re.IGNORECASE):
        issues.append("shell must load /app.js with defer")
    for token in ("canonical", "og:url", "og:image"):
        if PLACEHOLDER_HOST in html and strict:
            issues.append(f"shell {token} still uses the placeholder host")
            break
    return issues


def verify_rendered(html: str, *, strict: bool = False,
                    expect_noindex: bool | None = None) -> list[str]:
    """Check a server-rendered deep page returned by the gateway."""
    issues = [f"page is missing {label}" for label in _missing(html, RENDERED_REQUIRED)]
    if not re.search(r'<link\s+rel="canonical"\s+href="https?://[^"]+"', html, re.IGNORECASE):
        # Relative canonicals are only acceptable in non-strict/offline mode.
        if strict:
            issues.append("page needs an absolute canonical URL")
    blocks = re.findall(r'<script\s+type="application/ld\+json">(.*?)</script>',
                        html, re.IGNORECASE | re.DOTALL)
    if not blocks:
        issues.append("page has no JSON-LD block")
    for index, block in enumerate(blocks, 1):
        try:
            node = json.loads(block.replace("<\\/", "</"))
        except ValueError as exc:
            issues.append(f"JSON-LD block {index} is not valid JSON: {exc}")
            continue
        if not isinstance(node, dict) or "@context" not in node or "@type" not in node:
            issues.append(f"JSON-LD block {index} needs @context and @type")
    noindex = bool(re.search(r'<meta\s+name="robots"\s+content="[^"]*noindex',
                             html, re.IGNORECASE))
    if expect_noindex is True and not noindex:
        issues.append("thin/demo page must carry noindex")
    if expect_noindex is False and noindex:
        issues.append("indexable page must not carry noindex")
    if strict and PLACEHOLDER_HOST in html:
        issues.append(f"page still uses the {PLACEHOLDER_HOST} placeholder")
    return issues


def _object_body(source: str, marker: str) -> str:
    """Return the text inside the first object literal after ``marker``.

    A tiny quote-aware scanner is used instead of a regex because translation
    values contain ``{a}`` placeholders that must not count as braces.
    """
    start = source.find(marker)
    if start < 0:
        return ""
    cursor = source.find("{", start + len(marker))
    if cursor < 0:
        return ""
    depth, quote, escaped = 0, "", False
    for pos in range(cursor, len(source)):
        char = source[pos]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue
        if char in ("'", '"', "`"):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[cursor + 1:pos]
    return ""


def _object_keys(body: str) -> set[str]:
    pattern = re.compile(r"(?:^|,)\s*(?:'([^']+)'|\"([^\"]+)\"|([A-Za-z_$][\w$]*))\s*:")
    return {a or b or c for a, b, c in pattern.findall(body)}


def _object_values(body: str) -> list[str]:
    return re.findall(r"(?:^|,)\s*(?:'[^']+'|[A-Za-z_$][\w$]*)\s*:\s*"
                      r"('(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\")", body)


def verify_i18n(app_js: str, shell: str) -> list[str]:
    """Cross-check the shell's ``data-i`` keys against the locale catalogues."""
    langs_match = re.search(r"const\s+langs\s*=\s*\[([^\]]*)\]", app_js)
    if not langs_match:
        return ["app.js does not declare const langs"]
    languages = re.findall(r"'([^']+)'|\"([^\"]+)\"", langs_match.group(1))
    languages = [a or b for a, b in languages]
    if not languages:
        return ["app.js declares no languages"]

    names = _object_keys(_object_body(app_js, "const names="))
    dict_body = _object_body(app_js, "const dict=")
    issues: list[str] = []
    for language in languages:
        if language not in names:
            issues.append(f"locale {language} has no display name")
        block = _object_body(dict_body, (language if re.match(r"^\w+$", language)
                                         else f"'{language}'") + ":")
        if not block:
            issues.append(f"locale {language} has no dictionary")
        elif any(len(value) <= 2 for value in _object_values(block)):
            issues.append(f"locale {language} has an empty translation")

    english = set(_object_keys(_object_body(dict_body, "en:")))
    for match in re.finditer(r"Object\.assign\(dict\.en,\{", app_js):
        english |= _object_keys(_object_body(app_js[match.start():], "dict.en,"))
    keys = set(re.findall(r'data-i="([^"]+)"', shell))
    if not keys:
        issues.append("shell has no data-i localisation hooks")
    for key in sorted(keys - english):
        issues.append(f"shell key '{key}' is missing from dict.en")

    if "ar" not in languages or "en" not in languages:
        issues.append("both ar and en locales are required")
    if not re.search(r"dir\s*=\s*l\s*===\s*'ar'\s*\?", app_js):
        issues.append("setLang must set RTL direction for Arabic")
    if not re.search(r"dict\.en\[", app_js):
        issues.append("translation lookup must fall back to English")
    return issues


def verify_sitemap_index(xml: str, *, strict: bool = False) -> list[str]:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        return [f"sitemap index is not well-formed XML: {exc}"]
    if root.tag != SITEMAP_NS + "sitemapindex":
        return ["sitemap index has the wrong namespace/root element"]
    locs = [node.text or "" for node in root.iter(SITEMAP_NS + "loc")]
    kinds = []
    for loc in locs:
        match = re.search(r"/sitemap-([a-z]+)\.xml$", loc)
        if match:
            kinds.append(match.group(1))
        else:
            return [f"sitemap index points at unknown child: {loc}"]
    issues: list[str] = []
    for kind in SITEMAP_KINDS:
        if kind not in kinds:
            issues.append(f"sitemap index is missing /sitemap-{kind}.xml")
    if strict and any(PLACEHOLDER_HOST in loc for loc in locs):
        issues.append(f"sitemap index still uses the {PLACEHOLDER_HOST} placeholder")
    return issues


def verify_urlset(xml: str, kind: str = "", *, strict: bool = False,
                  expect_noindex_exclusion: bool = True) -> list[str]:
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        return [f"sitemap {kind or 'urlset'} is not well-formed XML: {exc}"]
    if root.tag != SITEMAP_NS + "urlset":
        return [f"sitemap {kind or 'urlset'} has the wrong namespace/root element"]
    urls = list(root.iter(SITEMAP_NS + "url"))
    if len(urls) > SITEMAP_LIMIT:
        return [f"sitemap {kind} exceeds the {SITEMAP_LIMIT}-URL protocol limit"]
    issues: list[str] = []
    for url in urls:
        loc_node = url.find(SITEMAP_NS + "loc")
        loc = (loc_node.text or "") if loc_node is not None else ""
        if not (loc.startswith("/") or re.match(r"^https?://", loc)):
            issues.append(f"sitemap {kind} has an invalid loc: {loc!r}")
        if strict and PLACEHOLDER_HOST in loc:
            issues.append(f"sitemap {kind} still uses the placeholder host")
        lastmod = url.find(SITEMAP_NS + "lastmod")
        if lastmod is not None and lastmod.text and not re.fullmatch(
                r"\d{4}-\d{2}-\d{2}", lastmod.text.strip()):
            issues.append(f"sitemap {kind} has an invalid lastmod: {lastmod.text!r}")
    if expect_noindex_exclusion and kind == "matches" and not urls:
        issues.append("match sitemap is empty (expected at least one stored fixture)")
    return issues


def verify_robots(text: str) -> list[str]:
    issues: list[str] = []
    lines = [line.strip() for line in text.splitlines()]
    if not any(line == "User-agent: *" for line in lines):
        issues.append("robots.txt has no global User-agent rule")
    for path in ROBOTS_DISALLOWS:
        if f"Disallow: {path}" not in lines:
            issues.append(f"robots.txt does not disallow {path}")
    if not any(line.startswith("Sitemap:") and line.endswith("/sitemap.xml")
               for line in lines):
        issues.append("robots.txt does not advertise /sitemap.xml")
    return issues


def verify_project(root: Any, *, strict: bool = False) -> dict[str, Any]:
    """Verify the checked-in shell and locale bundle under ``root``."""
    from pathlib import Path

    base = Path(root)
    shell = (base / "apps" / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (base / "apps" / "web" / "app.js").read_text(encoding="utf-8")
    issues = ([f"shell: {item}" for item in verify_shell(shell, strict=strict)]
              + [f"i18n: {item}" for item in verify_i18n(app_js, shell)])
    return {"status": "pass" if not issues else "fail",
            "strict": strict,
            "checks": {"shell": True, "i18n": True},
            "languages": len(re.findall(r"'([^']+)'|\"([^\"]+)\"",
                                        re.search(r"const\s+langs\s*=\s*\[([^\]]*)\]",
                                                  app_js).group(1))) if re.search(
                r"const\s+langs\s*=\s*\[([^\]]*)\]", app_js) else 0,
            "issues": issues}
