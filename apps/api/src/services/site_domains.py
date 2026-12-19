"""Match hosts and URLs against a site's registered domains.

A host belongs to a site when it equals the site's primary domain or one
of its additional domains, or is a subdomain of one of them. A registered
``www.`` prefix is ignored, so ``www.example.com`` also covers
``example.com`` and its other subdomains.

Registered domains and request hosts are normalised the same way: any
scheme, port, path, query and surrounding dots are dropped, and
internationalised names are compared in their punycode form.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

from fastapi import HTTPException, Request, status

from src.models.site import Site

logger = logging.getLogger(__name__)

# A stored domain is a DNS hostname. Single-label names such as localhost
# are allowed; spaces and a bare ``*`` are not.
_HOSTNAME_RE = re.compile(
    r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$"
)


def url_host(url: str | None) -> str | None:
    """Return the lower-cased hostname of a URL, or None if it has none."""
    if not url:
        return None
    try:
        return urlparse(url).hostname
    except ValueError:
        return None


def normalise_host(value: str | None) -> str:
    """Reduce a domain, host or URL to a bare, lower-case ASCII host.

    Returns an empty string when nothing usable remains, including when
    the name cannot be converted to punycode.
    """
    if not value:
        return ""
    raw = value.strip()
    if "://" not in raw:
        raw = f"//{raw}"
    host = (url_host(raw) or "").strip(".")
    if not host:
        return ""
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        return ""


def canonical_domain(value: str) -> str:
    """Return a domain as it should be stored.

    Accepts a hostname or a leading wildcard such as ``*.example.com``.
    A wildcard covers that domain and every subdomain. Schemes, paths,
    ports and a trailing dot are removed.
    """
    raw = value.strip()
    wildcard = raw.startswith("*.")
    host = normalise_host(raw[2:] if wildcard else raw)
    if not host or not _HOSTNAME_RE.match(host):
        raise ValueError("Enter a domain like example.com or *.example.com")
    if any(not label or len(label) > 63 for label in host.split(".")):
        raise ValueError("Enter a domain like example.com or *.example.com")
    if wildcard and "." not in host:
        raise ValueError("A wildcard needs a domain, like *.example.com")
    return f"*.{host}" if wildcard else host


def pattern_base(pattern: str) -> str:
    """The hostname a stored pattern covers, without a leading ``www.``.

    ``*.example.com`` and ``www.example.com`` both cover ``example.com``.
    """
    raw = pattern.strip()
    host = normalise_host(raw[2:] if raw.startswith("*.") else raw)
    return host.removeprefix("www.")


def concrete_host(pattern: str) -> str:
    """A hostname that can be opened for this pattern.

    ``*.example.com`` opens ``example.com``. Any other pattern is unchanged
    apart from a surrounding scheme or port.
    """
    raw = pattern.strip()
    host = normalise_host(raw[2:] if raw.startswith("*.") else raw)
    return host or pattern.strip()


def registered_patterns(site: Site) -> list[str]:
    """The site's primary domain followed by its additional domains."""
    return [site.domain, *(site.additional_domains or [])]


def host_matches_patterns(host: str | None, patterns: list[str] | set[str]) -> bool:
    """Return True if ``host`` is covered by any domain pattern.

    A pattern covers its own host and every subdomain. ``*.example.com``
    is the same coverage written explicitly: ``example.com`` and
    ``shop.example.com`` both match.
    """
    candidate = normalise_host(host)
    if not candidate:
        return False
    return any(_covers(pattern_base(pattern), candidate) for pattern in patterns)


def site_domains(site: Site) -> set[str]:
    """Return the site's primary and additional domains, normalised."""
    domains = {pattern_base(pattern) for pattern in registered_patterns(site)}
    domains.discard("")
    return domains


def host_matches_site(host: str | None, site: Site) -> bool:
    """Return True if ``host`` is one of the site's domains or a subdomain of one.

    Leading dots (as used in cookie ``Domain`` attributes) are accepted.
    ``*.example.com`` covers ``example.com`` and every subdomain.
    """
    return host_matches_patterns(host, registered_patterns(site))


def _covers(base: str, candidate: str) -> bool:
    return bool(base) and (candidate == base or candidate.endswith(f".{base}"))


def request_source_url(request: Request) -> str | None:
    """Return the request's ``Origin``, or its ``Referer`` when Origin is absent or ``null``."""
    origin = request.headers.get("origin", "").strip()
    if origin and origin.lower() != "null":
        return origin
    return request.headers.get("referer") or None


def require_host_on_site(host: str | None, site: Site, *, detail: str) -> None:
    """Raise 403 and log a warning unless ``host`` belongs to the site."""
    if host_matches_site(host, site):
        return
    logger.warning("%s: site %s, host %s", detail, site.id, host)
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _own_host(request: Request) -> str | None:
    host = request.headers.get("host")
    return url_host(f"//{host}") if host else None


def require_request_from_site(request: Request, site: Site) -> None:
    """Raise 403 and log a warning if the request's origin is outside the site.

    Requests from pages served by this API itself, such as the hosted
    cookies page, carry the API's own host as their origin and are
    accepted.
    """
    source = request_source_url(request)
    if source is None:
        return
    source_host = url_host(source)
    if source_host is not None and source_host == _own_host(request):
        return
    require_host_on_site(source_host, site, detail="Origin does not match site")
