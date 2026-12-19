import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, field_validator, model_validator

from src.schemas.banner_config import BannerConfig
from src.schemas.validators import coerce_blank_to_none, validate_optional_link_url
from src.services.site_domains import canonical_domain


class BlockingMode(StrEnum):
    OPT_IN = "opt_in"
    OPT_OUT = "opt_out"
    INFORMATIONAL = "informational"


# ── Site schemas ─────────────────────────────────────────────────────


def _clean_domains(value: list[str] | None) -> list[str] | None:
    """Normalise a domain list, dropping blanks and duplicates."""
    if value is None:
        return None
    cleaned: list[str] = []
    for item in value:
        if not item or not item.strip():
            continue
        domain = canonical_domain(item)
        if domain not in cleaned:
            cleaned.append(domain)
    return cleaned


def _without_primary(primary: str | None, domains: list[str] | None) -> list[str] | None:
    if domains is None or primary is None:
        return domains
    remaining = [domain for domain in domains if domain != primary]
    return remaining


class SiteCreate(BaseModel):
    domain: str = Field(min_length=1, max_length=255)
    display_name: str = Field(min_length=1, max_length=255)
    additional_domains: list[str] | None = None
    site_group_id: uuid.UUID | None = None
    start_scan: bool = Field(
        default=True,
        description="Start the site's first cookie scan as soon as it is created.",
    )

    @field_validator("domain")
    @classmethod
    def _check_domain(cls, value: str) -> str:
        return canonical_domain(value)

    @field_validator("additional_domains")
    @classmethod
    def _check_additional(cls, value: list[str] | None) -> list[str] | None:
        return _clean_domains(value)

    @model_validator(mode="after")
    def _drop_repeated_primary(self) -> "SiteCreate":
        # Assigning a field marks it as set. Leave an omitted list unset so
        # model_dump(exclude_unset=True) does not invent one.
        if "additional_domains" not in self.model_fields_set:
            return self
        self.additional_domains = _without_primary(self.domain, self.additional_domains)
        return self


class SiteUpdate(BaseModel):
    domain: str | None = Field(default=None, min_length=1, max_length=255)
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    additional_domains: list[str] | None = None
    site_group_id: uuid.UUID | None = None

    @field_validator("domain")
    @classmethod
    def _check_domain(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return canonical_domain(value)

    @field_validator("additional_domains")
    @classmethod
    def _check_additional(cls, value: list[str] | None) -> list[str] | None:
        return _clean_domains(value)

    @model_validator(mode="after")
    def _drop_repeated_primary(self) -> "SiteUpdate":
        if "additional_domains" not in self.model_fields_set:
            return self
        self.additional_domains = _without_primary(self.domain, self.additional_domains)
        return self


class SiteResponse(BaseModel):
    id: uuid.UUID
    organisation_id: uuid.UUID
    domain: str
    display_name: str
    is_active: bool
    additional_domains: list[str] | None = None
    site_group_id: uuid.UUID | None = None
    # ``None`` until the site's first publish.
    live_revision_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ── Site config schemas ──────────────────────────────────────────────


class SiteConfigCreate(BaseModel):
    blocking_mode: BlockingMode = BlockingMode.OPT_IN
    regional_modes: dict | None = None
    tcf_enabled: bool = False
    tcf_publisher_cc: str | None = Field(default=None, max_length=2)
    gpp_enabled: bool = True
    gpp_supported_apis: list[str] | None = None
    gpc_enabled: bool = True
    gpc_jurisdictions: list[str] | None = None
    gpc_global_honour: bool = False
    gcm_enabled: bool = True
    gcm_default: dict | None = None
    shopify_privacy_enabled: bool = False
    banner_config: BannerConfig | None = None
    privacy_policy_url: str | None = None
    terms_url: str | None = None
    scan_schedule_cron: str | None = None
    scan_max_pages: int = Field(default=50, ge=1, le=1000)
    consent_expiry_days: int = Field(default=365, ge=1, le=730)
    consent_retention_days: int | None = Field(default=None, ge=1, le=730)
    # None = inherit from the cascade (group → org → system). An
    # explicit list overrides; the resolver re-adds ``necessary``
    # if omitted and drops any unknown slugs.
    enabled_categories: list[str] | None = None
    # IAB vendor IDs disclosed to users in the CMP UI (TCF v2.3
    # DisclosedVendors segment). ``None`` inherits from the cascade.
    disclosed_vendor_ids: list[int] | None = None

    _check_link_urls = field_validator("privacy_policy_url", "terms_url")(
        validate_optional_link_url
    )


class SiteConfigUpdate(BaseModel):
    blocking_mode: BlockingMode | None = None
    regional_modes: dict | None = None
    tcf_enabled: bool | None = None
    tcf_publisher_cc: str | None = Field(default=None, max_length=2)
    gpp_enabled: bool | None = None
    gpp_supported_apis: list[str] | None = None
    gpc_enabled: bool | None = None
    gpc_jurisdictions: list[str] | None = None
    gpc_global_honour: bool | None = None
    gcm_enabled: bool | None = None
    gcm_default: dict | None = None
    shopify_privacy_enabled: bool | None = None
    banner_config: BannerConfig | None = None
    privacy_policy_url: str | None = None
    terms_url: str | None = None
    scan_schedule_cron: str | None = None
    scan_max_pages: int | None = Field(default=None, ge=1, le=1000)
    consent_expiry_days: int | None = Field(default=None, ge=1, le=730)
    consent_retention_days: int | None = Field(default=None, ge=1, le=730)
    enabled_categories: list[str] | None = None
    disclosed_vendor_ids: list[int] | None = None

    _coerce_blank = field_validator(
        "tcf_publisher_cc",
        "privacy_policy_url",
        "terms_url",
        "scan_schedule_cron",
        mode="before",
    )(coerce_blank_to_none)
    _check_link_urls = field_validator("privacy_policy_url", "terms_url")(
        validate_optional_link_url
    )


class SiteConfigResponse(BaseModel):
    """Site config as it should appear to the admin editor.

    Scalar fields are returned with the cascade applied: a column NULL
    on the row (because the operator reset it to inherit) is replaced
    with the effective value from the group / org / system layer before
    serialisation. The editor therefore always sees something concrete;
    source attribution (which layer supplied each value) lives on the
    sibling ``/inheritance`` endpoint.
    """

    id: uuid.UUID
    site_id: uuid.UUID
    blocking_mode: str
    regional_modes: dict | None
    tcf_enabled: bool
    tcf_publisher_cc: str | None = None
    gpp_enabled: bool = True
    gpp_supported_apis: list[str] | None = None
    gpc_enabled: bool = True
    gpc_jurisdictions: list[str] | None = None
    gpc_global_honour: bool = False
    gcm_enabled: bool
    gcm_default: dict | None = None
    shopify_privacy_enabled: bool = False
    banner_config: dict | None = None
    privacy_policy_url: str | None = None
    terms_url: str | None = None
    scan_schedule_cron: str | None = None
    scan_max_pages: int = 50
    consent_expiry_days: int = 365
    consent_retention_days: int | None = None
    enabled_categories: list[str] | None = None
    disclosed_vendor_ids: list[int] | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SiteInstallResponse(BaseModel):
    """What a site needs to install the banner."""

    api_base: str | None = Field(
        description="Where browsers reach the API, or null to use the admin UI's address."
    )
    cdn_base: str | None = Field(
        description="Where the banner scripts are served, or null to use the admin UI's address."
    )
    domains: list[str] = Field(description="The domains the banner works on.")
