import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class LegalDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A privacy policy, terms of service, cookie policy or custom legal page.

    Documents belong to a site and are drafted like other configuration:
    visitors see them only after the site is published. Each locale of a
    document is its own row, keyed by ``slug``.
    """

    __tablename__ = "legal_documents"
    __table_args__ = (
        UniqueConstraint("site_id", "slug", "locale", name="uq_legal_documents_site_slug_locale"),
    )

    site_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sites.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body_markdown: Mapped[str] = mapped_column(Text, nullable=False)

    site: Mapped["Site"] = relationship(back_populates="legal_documents")  # noqa: F821
