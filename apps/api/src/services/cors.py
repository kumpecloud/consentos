"""Dynamic CORS origin validation.

Allows the statically configured origins plus every host that belongs to
an active site. Adding a domain in the admin UI takes effect on the next
request; it does not require a new ``ALLOWED_ORIGINS`` value or a redeploy.
"""

from __future__ import annotations

import asyncio
import logging
import time
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.site import Site
from src.services.site_domains import host_matches_patterns

logger = logging.getLogger(__name__)

# How long a successful domain listing is reused. A host that is not in
# this snapshot triggers one immediate reload, so a newly saved domain is
# not stuck behind the TTL.
_CACHE_TTL_SECONDS = 30.0
# Concurrent misses share one reload instead of each querying the database.
_REFRESH_COALESCE_SECONDS = 1.0

_cached_domains: set[str] | None = None
_cached_at: float = 0.0
_cache_lock = asyncio.Lock()


def extract_domain_from_origin(origin: str) -> str | None:
    """Extract the hostname from an origin URL.

    e.g. 'https://example.com:443' → 'example.com'
    """
    try:
        parsed = urlparse(origin)
        return parsed.hostname
    except Exception:
        return None


async def get_allowed_domains(db: AsyncSession) -> set[str]:
    """Fetch all registered domains (primary + additional) from active sites."""
    result = await db.execute(
        select(Site.domain, Site.additional_domains).where(
            Site.is_active.is_(True),
            Site.deleted_at.is_(None),
        )
    )

    domains: set[str] = set()
    for row in result.all():
        domains.add(row.domain.lower())
        if row.additional_domains:
            for d in row.additional_domains:
                domains.add(d.lower())

    return domains


def clear_domain_cache() -> None:
    """Drop the in-process domain cache. Tests use this to isolate cases."""
    global _cached_domains, _cached_at
    _cached_domains = None
    _cached_at = 0.0


async def load_registered_domains(*, force: bool = False) -> set[str]:
    """Return active site domains, reusing a short-lived in-process cache.

    ``force`` reloads immediately, except when another request already
    reloaded within the last second. A database error keeps the previous
    snapshot so a blip does not lock out every banner.
    """
    global _cached_domains, _cached_at
    now = time.monotonic()
    ttl = _REFRESH_COALESCE_SECONDS if force else _CACHE_TTL_SECONDS
    if _cached_domains is not None and now - _cached_at < ttl:
        return _cached_domains

    async with _cache_lock:
        now = time.monotonic()
        ttl = _REFRESH_COALESCE_SECONDS if force else _CACHE_TTL_SECONDS
        if _cached_domains is not None and now - _cached_at < ttl:
            return _cached_domains
        try:
            domains = await _fetch_registered_domains()
        except Exception:
            logger.warning("Could not load site domains for CORS", exc_info=True)
            return set() if _cached_domains is None else _cached_domains
        _cached_domains = domains
        _cached_at = time.monotonic()
        return domains


async def _fetch_registered_domains() -> set[str]:
    from src.db.session import async_session_factory

    async with async_session_factory() as session:
        return await get_allowed_domains(session)


def is_origin_allowed(
    origin: str,
    static_origins: list[str],
    registered_domains: set[str],
) -> bool:
    """Check if an origin is allowed by the static list or a registered site.

    A registered domain covers that host, its ``www`` form, and its
    subdomains. ``*.example.com`` does the same. The match is on the host
    only, so a different registrable name such as ``notexample.com`` does
    not match.

    Args:
        origin: The Origin header value (e.g. 'https://example.com').
        static_origins: Statically configured allowed origins from settings.
        registered_domains: Set of registered site domains from the database.

    Returns:
        True if the origin is allowed.
    """
    if origin in static_origins or "*" in static_origins:
        return True
    return host_matches_patterns(extract_domain_from_origin(origin), registered_domains)


async def origin_is_allowed(origin: str, static_origins: list[str]) -> bool:
    """Return True for a configured origin or a host of an active site.

    Static origins, including the admin UI, are decided without a database
    query. A host missing from the cached site list triggers one refresh,
    so a domain saved in the admin UI is allowed on the next request.
    """
    if is_origin_allowed(origin, static_origins, set()):
        return True
    cached = await load_registered_domains()
    if is_origin_allowed(origin, [], cached):
        return True
    refreshed = await load_registered_domains(force=True)
    return is_origin_allowed(origin, [], refreshed)
