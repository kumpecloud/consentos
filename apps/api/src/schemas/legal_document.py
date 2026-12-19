import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator

from src.services.legal_documents import ALL_KINDS, LOCALE_RE, canonical_locale, slug_for_kind


class LegalDocumentKind(StrEnum):
    PRIVACY_POLICY = "privacy_policy"
    TERMS_OF_SERVICE = "terms_of_service"
    COOKIE_POLICY = "cookie_policy"
    CUSTOM = "custom"


def _validate_locale(value: str) -> str:
    locale = canonical_locale(value)
    if not LOCALE_RE.match(locale):
        raise ValueError("locale must look like 'en', 'en-GB' or 'zh-Hans-CN'")
    return locale


class LegalDocumentCreate(BaseModel):
    kind: LegalDocumentKind
    slug: str | None = Field(default=None, max_length=80)
    locale: str = Field(default="en", min_length=2, max_length=10)
    title: str = Field(min_length=1, max_length=200)
    body_markdown: str = Field(min_length=1, max_length=200_000)

    @field_validator("locale")
    @classmethod
    def check_locale(cls, value: str) -> str:
        return _validate_locale(value)

    @field_validator("title", "body_markdown")
    @classmethod
    def strip_required(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped

    @model_validator(mode="after")
    def assign_slug(self) -> "LegalDocumentCreate":
        if self.kind.value not in ALL_KINDS:
            raise ValueError("unknown document kind")
        if self.kind == LegalDocumentKind.CUSTOM:
            self.slug = slug_for_kind(self.kind.value, self.slug)
        else:
            self.slug = slug_for_kind(self.kind.value, None)
        return self


class LegalDocumentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body_markdown: str | None = Field(default=None, min_length=1, max_length=200_000)
    expected_updated_at: datetime

    @model_validator(mode="before")
    @classmethod
    def reject_null_fields(cls, data: object) -> object:
        if isinstance(data, dict):
            for field in ("title", "body_markdown"):
                if field in data and data[field] is None:
                    raise ValueError(f"{field} must not be null")
        return data

    @field_validator("title", "body_markdown")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("must not be blank")
        return stripped


class LegalDocumentResponse(BaseModel):
    id: uuid.UUID
    site_id: uuid.UUID
    kind: str
    slug: str
    locale: str
    title: str
    body_markdown: str
    public_path: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
