"""Legal documents: kinds, public paths, locale selection and hosted URLs."""

from __future__ import annotations

import re
import uuid
from typing import Any
from urllib.parse import quote

from src.config.settings import configured_base_url, get_settings
from src.services.legal_markdown import render_markdown

KIND_PRIVACY = "privacy_policy"
KIND_TERMS = "terms_of_service"
KIND_COOKIE = "cookie_policy"
KIND_CUSTOM = "custom"

BUILTIN_KINDS = frozenset({KIND_PRIVACY, KIND_TERMS, KIND_COOKIE})
ALL_KINDS = BUILTIN_KINDS | {KIND_CUSTOM}

BUILTIN_SLUGS = {
    KIND_PRIVACY: "privacy",
    KIND_TERMS: "terms",
    KIND_COOKIE: "cookie-policy",
}
BUILTIN_PATHS = {
    KIND_PRIVACY: "privacy",
    KIND_TERMS: "terms",
    KIND_COOKIE: "cookie-policy",
}
RESERVED_SLUGS = frozenset({"privacy", "terms", "cookie-policy", "cookies", "policies"})

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")

KIND_TITLES = {
    KIND_PRIVACY: "Privacy policy",
    KIND_TERMS: "Terms of service",
    KIND_COOKIE: "Cookie policy",
}


def slug_for_kind(kind: str, slug: str | None) -> str:
    """Return the stored slug for a document kind."""
    if kind in BUILTIN_SLUGS:
        return BUILTIN_SLUGS[kind]
    if not slug or not SLUG_RE.match(slug) or slug in RESERVED_SLUGS:
        raise ValueError("Custom documents need a slug of lowercase letters, numbers and hyphens")
    return slug


def public_path(site_id: uuid.UUID | str, kind: str, slug: str) -> str:
    """Path of the hosted page for a document, without the origin."""
    if kind in BUILTIN_PATHS:
        return f"/c/{site_id}/{BUILTIN_PATHS[kind]}"
    return f"/c/{site_id}/policies/{slug}"


def canonical_locale(value: str) -> str:
    """Normalise a locale tag so ``en`` and ``EN`` identify the same document."""
    parts = value.strip().split("-")
    language = parts[0].lower()
    rest: list[str] = []
    for part in parts[1:]:
        if len(part) == 4 and part.isalpha():
            rest.append(part.title())
        elif len(part) == 2 and part.isalpha():
            rest.append(part.upper())
        elif len(part) == 3 and part.isdigit():
            rest.append(part)
        else:
            rest.append(part.lower())
    return "-".join([language, *rest])


def hosted_url(
    base: str,
    site_id: uuid.UUID | str,
    kind: str,
    slug: str,
    locale: str | None = None,
) -> str:
    url = f"{base.rstrip('/')}{public_path(site_id, kind, slug)}"
    if locale:
        return f"{url}?locale={quote(locale, safe='-')}"
    return url


def public_base_url(request_base: str | None = None) -> str:
    """Origin used in hosted policy URLs."""
    configured = configured_base_url(get_settings().public_api_url)
    if configured:
        return configured
    if request_base:
        return request_base.rstrip("/")
    return ""


def document_payload(document: Any) -> dict[str, Any]:
    """JSON-serialisable snapshot of a draft document row."""
    return {
        "kind": document.kind,
        "slug": document.slug,
        "locale": document.locale,
        "title": document.title,
        "body_markdown": document.body_markdown,
    }


def select_document(
    documents: list[dict[str, Any]], slug: str, locale: str | None
) -> dict[str, Any] | None:
    """Pick one locale of a document, falling back to English then any locale."""
    matches = [doc for doc in documents if doc.get("slug") == slug]
    if not matches:
        return None
    by_locale = {str(doc.get("locale", "")).lower(): doc for doc in matches}
    if locale:
        requested = locale.lower()
        for candidate in (requested, requested.split("-")[0]):
            if candidate in by_locale:
                return by_locale[candidate]
    for fallback in ("en", "en-gb", "en-us"):
        if fallback in by_locale:
            return by_locale[fallback]
    return matches[0]


def apply_hosted_policy_urls(
    public: dict[str, Any],
    snapshot: dict[str, Any],
    *,
    site_id: uuid.UUID | str,
    base_url: str,
    locale: str | None = None,
) -> dict[str, Any]:
    """Fill empty banner policy links with the hosted pages, when those exist."""
    documents = snapshot.get("legal_documents") or []
    kinds = {doc.get("kind") for doc in documents}
    if not public.get("privacy_policy_url") and KIND_PRIVACY in kinds:
        public["privacy_policy_url"] = hosted_url(
            base_url, site_id, KIND_PRIVACY, "privacy", locale=locale
        )
    if not public.get("terms_url") and KIND_TERMS in kinds:
        public["terms_url"] = hosted_url(base_url, site_id, KIND_TERMS, "terms", locale=locale)
    return public


def render_document_page(
    *,
    site_name: str,
    title: str,
    body_markdown: str,
    locale: str,
) -> str:
    """A complete HTML page for a hosted legal document."""
    body = render_markdown(body_markdown)
    safe_title = _esc(title)
    safe_site = _esc(site_name)
    safe_locale = _esc(locale)
    heading = "" if _leading_h1_matches(body, safe_title) else f"<h1>{safe_title}</h1>"
    return f"""<!DOCTYPE html>
<html lang="{safe_locale}">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{safe_title} — {safe_site}</title>
    <style>
        body {{
            margin: 0;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            color: #0E1929;
            background: #FFFFFF;
            line-height: 1.6;
        }}
        main {{ max-width: 720px; margin: 0 auto; padding: 40px 20px; }}
        h1, h2, h3, h4, h5, h6 {{ line-height: 1.3; }}
        a {{ color: #2C6AE4; }}
        table {{ border-collapse: collapse; width: 100%; margin: 1em 0; }}
        th, td {{ border: 1px solid #D5DDEA; padding: 8px 10px; text-align: left; }}
        pre {{ background: #F4F7FB; padding: 12px; overflow-x: auto; }}
        code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.9em; }}
        blockquote {{ margin: 1em 0; padding-left: 1em; border-left: 3px solid #D5DDEA; color: #5A6E96; }}
        footer {{ max-width: 720px; margin: 32px auto 48px; padding: 0 20px; color: #5A6E96; font-size: 13px; }}
        footer a {{ color: inherit; }}
    </style>
</head>
<body>
    <main>
        {heading}
        {body}
    </main>
    <footer>
        {_esc(site_name)} · Powered by <a href="https://www.consentos.dev">ConsentOS</a>
    </footer>
</body>
</html>"""


def _leading_h1_matches(body: str, safe_title: str) -> bool:
    """True when the rendered body already opens with this document title."""
    stripped = body.lstrip()
    if not stripped.startswith("<h1>"):
        return False
    end = stripped.find("</h1>")
    if end == -1:
        return False
    return stripped[4:end] == safe_title


def _esc(value: str) -> str:
    return (
        value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
