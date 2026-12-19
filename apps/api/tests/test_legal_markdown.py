"""Unit tests for the legal-document Markdown renderer."""

from src.schemas.legal_document import LegalDocumentCreate, LegalDocumentUpdate
from src.services.config_snapshot import comparable_snapshot, snapshot_content_hash
from src.services.legal_documents import (
    apply_hosted_policy_urls,
    canonical_locale,
    public_path,
    render_document_page,
    select_document,
    slug_for_kind,
)
from src.services.legal_markdown import render_markdown


class TestRenderMarkdown:
    def test_headings_and_paragraphs(self):
        html = render_markdown("# Title\n\nHello world.")
        assert "<h1>Title</h1>" in html
        assert "<p>Hello world.</p>" in html

    def test_escapes_raw_html(self):
        html = render_markdown("<script>alert(1)</script>")
        assert "<script>" not in html
        assert "&lt;script&gt;" in html

    def test_links_allow_http_and_reject_javascript(self):
        html = render_markdown("[OK](https://example.com) [Bad](javascript:alert(1))")
        assert 'href="https://example.com"' in html
        assert "javascript:" not in html
        assert "Bad" in html

    def test_lists_and_tables(self):
        html = render_markdown(
            "- one\n- two\n\n| Cookie | Purpose |\n| --- | --- |\n| _ga | Analytics |"
        )
        assert "<ul><li>one</li><li>two</li></ul>" in html
        assert "<th>Cookie</th>" in html
        assert "<td>_ga</td>" in html


class TestLegalDocumentHelpers:
    def test_builtin_slugs(self):
        assert slug_for_kind("privacy_policy", None) == "privacy"
        assert slug_for_kind("custom", "imprint") == "imprint"

    def test_custom_slug_rejects_reserved_names(self):
        try:
            slug_for_kind("custom", "privacy")
        except ValueError:
            return
        raise AssertionError("reserved slug should be rejected")

    def test_selects_locale_then_english(self):
        documents = [
            {"slug": "privacy", "locale": "en", "title": "EN"},
            {"slug": "privacy", "locale": "fr", "title": "FR"},
        ]
        assert select_document(documents, "privacy", "fr-CA")["title"] == "FR"
        assert select_document(documents, "privacy", "de")["title"] == "EN"

    def test_public_paths(self):
        assert public_path("site", "privacy_policy", "privacy") == "/c/site/privacy"
        assert public_path("site", "custom", "imprint") == "/c/site/policies/imprint"

    def test_fills_empty_banner_links(self):
        public = {"privacy_policy_url": None, "terms_url": "https://example.com/terms"}
        snapshot = {
            "legal_documents": [
                {"kind": "privacy_policy", "slug": "privacy"},
                {"kind": "terms_of_service", "slug": "terms"},
            ]
        }
        filled = apply_hosted_policy_urls(
            public, snapshot, site_id="abc", base_url="https://cmp.example"
        )
        assert filled["privacy_policy_url"] == "https://cmp.example/c/abc/privacy"
        assert filled["terms_url"] == "https://example.com/terms"

    def test_hosted_links_keep_the_banner_locale(self):
        public = {"privacy_policy_url": None, "terms_url": None}
        snapshot = {
            "legal_documents": [
                {"kind": "privacy_policy", "slug": "privacy"},
                {"kind": "terms_of_service", "slug": "terms"},
            ]
        }
        filled = apply_hosted_policy_urls(
            public,
            snapshot,
            site_id="abc",
            base_url="https://cmp.example",
            locale="fr-CA",
        )
        assert filled["privacy_policy_url"] == "https://cmp.example/c/abc/privacy?locale=fr-CA"
        assert filled["terms_url"] == "https://cmp.example/c/abc/terms?locale=fr-CA"

    def test_page_does_not_repeat_a_leading_heading(self):
        html = render_document_page(
            site_name="Example",
            title="Privacy Policy",
            body_markdown="# Privacy Policy\n\nHello.",
            locale="en",
        )
        assert html.count("<h1>") == 1

    def test_page_keeps_title_when_leading_heading_differs(self):
        html = render_document_page(
            site_name="Example",
            title="Privacy Policy",
            body_markdown="# Introduction\n\nHello.",
            locale="en",
        )
        assert "<h1>Privacy Policy</h1>" in html
        assert "<h1>Introduction</h1>" in html

    def test_canonical_locale_and_script_tags(self):
        assert canonical_locale("EN-gb") == "en-GB"
        created = LegalDocumentCreate(
            kind="privacy_policy",
            locale="zh-Hans-CN",
            title="隐私政策",
            body_markdown="内容",
        )
        assert created.locale == "zh-Hans-CN"

    def test_update_rejects_explicit_nulls(self):
        try:
            LegalDocumentUpdate.model_validate(
                {"title": None, "expected_updated_at": "2026-01-01T00:00:00Z"}
            )
        except ValueError:
            return
        raise AssertionError("null title should be rejected")

    def test_upgrade_hash_ignores_format_and_missing_documents(self):
        old = {"format": 1, "config": {"blocking_mode": "opt_in"}, "translations": {}}
        new = {
            "format": 2,
            "config": {"blocking_mode": "opt_in"},
            "translations": {},
            "legal_documents": [],
        }
        assert comparable_snapshot(old) == comparable_snapshot(new)
        assert snapshot_content_hash(old) == snapshot_content_hash(new)
