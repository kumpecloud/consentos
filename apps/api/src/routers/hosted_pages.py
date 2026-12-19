"""Hosted public pages: cookie management and legal documents.

``/c/<site_id>/cookies`` is a tiny HTML stub that loads the ConsentOS
banner bundle so it can render the cookies-management widget.

``/c/<site_id>/privacy``, ``/terms``, ``/cookie-policy`` and
``/policies/<slug>`` serve the site's published legal documents.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.models.site import Site
from src.services.config_publishing import get_live_revision
from src.services.legal_documents import render_document_page, select_document

router = APIRouter(prefix="/c", tags=["hosted-pages"])


@router.get("/{site_id}/cookies", response_class=HTMLResponse)
async def hosted_cookies_page(
    site_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> str:
    """Public hosted cookie management page."""
    site_result = await db.execute(
        select(Site).where(Site.id == site_id, Site.deleted_at.is_(None))
    )
    site = site_result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    site_name = site.display_name or site.domain
    api_base = str(request.base_url).rstrip("/")

    return _render_stub(site_id=site_id, site_name=site_name, api_base=api_base)


@router.get("/{site_id}/privacy", response_class=HTMLResponse)
async def hosted_privacy_policy(
    site_id: uuid.UUID,
    request: Request,
    locale: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> str:
    return await _hosted_legal_document(site_id, "privacy", request, locale, db)


@router.get("/{site_id}/terms", response_class=HTMLResponse)
async def hosted_terms(
    site_id: uuid.UUID,
    request: Request,
    locale: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> str:
    return await _hosted_legal_document(site_id, "terms", request, locale, db)


@router.get("/{site_id}/cookie-policy", response_class=HTMLResponse)
async def hosted_cookie_policy(
    site_id: uuid.UUID,
    request: Request,
    locale: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> str:
    return await _hosted_legal_document(site_id, "cookie-policy", request, locale, db)


@router.get("/{site_id}/policies/{slug}", response_class=HTMLResponse)
async def hosted_custom_policy(
    site_id: uuid.UUID,
    slug: str,
    request: Request,
    locale: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> str:
    return await _hosted_legal_document(site_id, slug, request, locale, db)


async def _hosted_legal_document(
    site_id: uuid.UUID,
    slug: str,
    request: Request,
    locale: str | None,
    db: AsyncSession,
) -> str:
    site_result = await db.execute(
        select(Site).where(
            Site.id == site_id,
            Site.is_active.is_(True),
            Site.deleted_at.is_(None),
        )
    )
    site = site_result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    revision = await get_live_revision(db, site_id)
    if revision is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    document = select_document(
        revision.snapshot.get("legal_documents") or [],
        slug,
        locale or _accept_language(request),
    )
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    return render_document_page(
        site_name=site.display_name or site.domain,
        title=document["title"],
        body_markdown=document["body_markdown"],
        locale=document["locale"],
    )


def _accept_language(request: Request) -> str | None:
    header = request.headers.get("accept-language")
    if not header:
        return None
    first = header.split(",")[0].split(";")[0].strip()
    return first or None


def _render_stub(*, site_id: uuid.UUID, site_name: str, api_base: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cookie Preferences — {_esc(site_name)}</title>
    <style>
        body {{
            margin: 0;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            color: #0E1929;
            background: #FFFFFF;
            line-height: 1.6;
        }}
        main {{ max-width: 720px; margin: 0 auto; padding: 40px 20px; }}
        footer {{ max-width: 720px; margin: 32px auto 48px; padding: 0 20px; color: #5A6E96; font-size: 13px; }}
        footer a {{ color: inherit; }}
    </style>
    <script
        src="/consent-loader.js"
        data-site-id="{site_id}"
        data-api-base="{_esc(api_base)}"
        async></script>
</head>
<body>
    <main>
        <div data-consentos-cookies></div>
    </main>
    <footer>
        Powered by <a href="https://www.consentos.dev">ConsentOS</a>
    </footer>
</body>
</html>"""


def _esc(s: str) -> str:
    """Basic HTML escaping."""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
