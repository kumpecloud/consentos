"""add legal_documents

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-19

Per-site privacy policies, terms of service, cookie policies and custom
legal pages. Each locale of a document is its own row. Visitors see the
published revision, not the draft.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "legal_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "site_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sites.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("locale", sa.String(10), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body_markdown", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "site_id", "slug", "locale", name="uq_legal_documents_site_slug_locale"
        ),
    )
    op.create_index("ix_legal_documents_site_id", "legal_documents", ["site_id"])


def downgrade() -> None:
    op.drop_index("ix_legal_documents_site_id", table_name="legal_documents")
    op.drop_table("legal_documents")
