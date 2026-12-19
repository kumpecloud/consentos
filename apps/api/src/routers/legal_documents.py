"""Draft legal documents for a site: privacy, terms, cookie policy and custom pages."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.db import get_db
from src.models.legal_document import LegalDocument
from src.models.site import Site
from src.schemas.auth import CurrentUser
from src.schemas.legal_document import (
    LegalDocumentCreate,
    LegalDocumentResponse,
    LegalDocumentUpdate,
)
from src.services.config_publishing import lock_site_row
from src.services.dependencies import require_role
from src.services.legal_documents import public_path, render_document_page

router = APIRouter(prefix="/sites/{site_id}/legal-documents", tags=["legal-documents"])


async def _get_org_site(site_id: uuid.UUID, organisation_id: uuid.UUID, db: AsyncSession) -> Site:
    result = await db.execute(
        select(Site).where(
            Site.id == site_id,
            Site.organisation_id == organisation_id,
            Site.deleted_at.is_(None),
        )
    )
    site = result.scalar_one_or_none()
    if site is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")
    return site


def _to_response(document: LegalDocument) -> LegalDocumentResponse:
    return LegalDocumentResponse(
        id=document.id,
        site_id=document.site_id,
        kind=document.kind,
        slug=document.slug,
        locale=document.locale,
        title=document.title,
        body_markdown=document.body_markdown,
        public_path=public_path(document.site_id, document.kind, document.slug),
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


async def _get_document(
    site_id: uuid.UUID, document_id: uuid.UUID, db: AsyncSession
) -> LegalDocument:
    result = await db.execute(
        select(LegalDocument).where(
            LegalDocument.id == document_id,
            LegalDocument.site_id == site_id,
        )
    )
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


def _duplicate_detail(slug: str, locale: str) -> str:
    return f"A '{slug}' document already exists for locale '{locale}'"


@router.get("/", response_model=list[LegalDocumentResponse])
async def list_legal_documents(
    site_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_role("owner", "admin", "editor", "viewer")),
    db: AsyncSession = Depends(get_db),
) -> list[LegalDocumentResponse]:
    """List the site's draft legal documents."""
    await _get_org_site(site_id, current_user.organisation_id, db)
    result = await db.execute(
        select(LegalDocument)
        .where(LegalDocument.site_id == site_id)
        .order_by(LegalDocument.kind, LegalDocument.slug, LegalDocument.locale)
    )
    return [_to_response(document) for document in result.scalars().all()]


@router.post("/", response_model=LegalDocumentResponse, status_code=status.HTTP_201_CREATED)
async def create_legal_document(
    site_id: uuid.UUID,
    body: LegalDocumentCreate,
    current_user: CurrentUser = Depends(require_role("owner", "admin", "editor")),
    db: AsyncSession = Depends(get_db),
) -> LegalDocumentResponse:
    """Create a draft legal document.

    Visitors see it once the site is published.
    """
    await _get_org_site(site_id, current_user.organisation_id, db)
    await lock_site_row(db, site_id)
    existing = await db.execute(
        select(LegalDocument).where(
            LegalDocument.site_id == site_id,
            LegalDocument.slug == body.slug,
            LegalDocument.locale == body.locale,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_duplicate_detail(body.slug or "", body.locale),
        )
    document = LegalDocument(
        site_id=site_id,
        kind=body.kind.value,
        slug=body.slug or "",
        locale=body.locale,
        title=body.title,
        body_markdown=body.body_markdown,
    )
    db.add(document)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_duplicate_detail(body.slug or "", body.locale),
        ) from exc
    await db.refresh(document)
    return _to_response(document)


@router.get("/{document_id}", response_model=LegalDocumentResponse)
async def get_legal_document(
    site_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_role("owner", "admin", "editor", "viewer")),
    db: AsyncSession = Depends(get_db),
) -> LegalDocumentResponse:
    await _get_org_site(site_id, current_user.organisation_id, db)
    return _to_response(await _get_document(site_id, document_id, db))


@router.get("/{document_id}/preview", response_class=HTMLResponse)
async def preview_legal_document(
    site_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_role("owner", "admin", "editor", "viewer")),
    db: AsyncSession = Depends(get_db),
) -> str:
    """Render the draft document as the hosted page will look."""
    site = await _get_org_site(site_id, current_user.organisation_id, db)
    document = await _get_document(site_id, document_id, db)
    return render_document_page(
        site_name=site.display_name or site.domain,
        title=document.title,
        body_markdown=document.body_markdown,
        locale=document.locale,
    )


@router.patch("/{document_id}", response_model=LegalDocumentResponse)
async def update_legal_document(
    site_id: uuid.UUID,
    document_id: uuid.UUID,
    body: LegalDocumentUpdate,
    current_user: CurrentUser = Depends(require_role("owner", "admin", "editor")),
    db: AsyncSession = Depends(get_db),
) -> LegalDocumentResponse:
    """Update a draft legal document. Visitors see it after publish."""
    await _get_org_site(site_id, current_user.organisation_id, db)
    await lock_site_row(db, site_id)
    document = await _get_document(site_id, document_id, db)
    if document.updated_at != body.expected_updated_at:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This document was updated by someone else. Reload and try again.",
        )
    updates = body.model_dump(exclude_unset=True, exclude={"expected_updated_at"})
    if not updates:
        return _to_response(document)
    for field, value in updates.items():
        setattr(document, field, value)
    await db.flush()
    await db.refresh(document)
    return _to_response(document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_legal_document(
    site_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_role("owner", "admin")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a draft legal document. The live page stays until publish."""
    await _get_org_site(site_id, current_user.organisation_id, db)
    await lock_site_row(db, site_id)
    document = await _get_document(site_id, document_id, db)
    await db.delete(document)
    await db.flush()
