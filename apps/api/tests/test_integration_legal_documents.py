"""Integration tests for hosted legal documents."""

from tests.conftest import create_test_site, requires_db
from tests.test_integration_config_publishing import _publish_draft


@requires_db
class TestLegalDocuments:
    async def test_draft_is_not_public_until_publish(self, db_client, auth_headers):
        site_id = await create_test_site(db_client, auth_headers)
        created = await db_client.post(
            f"/api/v1/sites/{site_id}/legal-documents/",
            headers=auth_headers,
            json={
                "kind": "privacy_policy",
                "locale": "en",
                "title": "Privacy Policy",
                "body_markdown": "# Privacy\n\nWe keep this short.",
            },
        )
        assert created.status_code == 201, created.text
        document = created.json()
        assert document["slug"] == "privacy"
        assert document["public_path"] == f"/c/{site_id}/privacy"

        unpublished = await db_client.get(f"/c/{site_id}/privacy")
        assert unpublished.status_code == 404

        await _publish_draft(db_client, auth_headers, site_id)

        live = await db_client.get(f"/c/{site_id}/privacy")
        assert live.status_code == 200
        assert "We keep this short." in live.text
        assert "Privacy Policy" in live.text

        banner = await db_client.get(f"/api/v1/config/sites/{site_id}/geo-resolved?locale=fr")
        assert banner.status_code == 200
        assert banner.json()["privacy_policy_url"].endswith(f"/c/{site_id}/privacy?locale=fr")

        effective = await db_client.get(f"/api/v1/config/sites/{site_id}")
        assert effective.status_code == 200
        assert effective.json()["privacy_policy_url"].endswith(f"/c/{site_id}/privacy")

    async def test_custom_page_and_locale_fallback(self, db_client, auth_headers):
        site_id = await create_test_site(db_client, auth_headers)
        for locale, title, body in (
            ("en", "Imprint", "English imprint"),
            ("fr", "Mentions", "Mentions legales"),
        ):
            resp = await db_client.post(
                f"/api/v1/sites/{site_id}/legal-documents/",
                headers=auth_headers,
                json={
                    "kind": "custom",
                    "slug": "imprint",
                    "locale": locale,
                    "title": title,
                    "body_markdown": body,
                },
            )
            assert resp.status_code == 201, resp.text

        await _publish_draft(db_client, auth_headers, site_id)

        french = await db_client.get(f"/c/{site_id}/policies/imprint?locale=fr")
        assert french.status_code == 200
        assert "Mentions legales" in french.text

        fallback = await db_client.get(f"/c/{site_id}/policies/imprint?locale=de")
        assert fallback.status_code == 200
        assert "English imprint" in fallback.text

    async def test_duplicate_locale_is_rejected(self, db_client, auth_headers):
        site_id = await create_test_site(db_client, auth_headers)
        body = {
            "kind": "cookie_policy",
            "locale": "en",
            "title": "Cookie Policy",
            "body_markdown": "Cookies.",
        }
        first = await db_client.post(
            f"/api/v1/sites/{site_id}/legal-documents/",
            headers=auth_headers,
            json=body,
        )
        assert first.status_code == 201, first.text
        second = await db_client.post(
            f"/api/v1/sites/{site_id}/legal-documents/",
            headers=auth_headers,
            json=body,
        )
        assert second.status_code == 409

    async def test_discard_restores_published_documents(self, db_client, auth_headers):
        site_id = await create_test_site(db_client, auth_headers)
        created = await db_client.post(
            f"/api/v1/sites/{site_id}/legal-documents/",
            headers=auth_headers,
            json={
                "kind": "terms_of_service",
                "locale": "en",
                "title": "Terms",
                "body_markdown": "Original terms.",
            },
        )
        document_id = created.json()["id"]
        await _publish_draft(db_client, auth_headers, site_id)

        updated = await db_client.patch(
            f"/api/v1/sites/{site_id}/legal-documents/{document_id}",
            headers=auth_headers,
            json={
                "body_markdown": "Changed terms.",
                "expected_updated_at": created.json()["updated_at"],
            },
        )
        assert updated.status_code == 200, updated.text

        live = await db_client.get(f"/c/{site_id}/terms")
        assert "Original terms." in live.text
        assert "Changed terms." not in live.text

        discarded = await db_client.post(
            f"/api/v1/config/sites/{site_id}/discard", headers=auth_headers
        )
        assert discarded.status_code == 200, discarded.text
        restored = await db_client.get(
            f"/api/v1/sites/{site_id}/legal-documents/{document_id}",
            headers=auth_headers,
        )
        assert restored.json()["body_markdown"] == "Original terms."

    async def test_stale_update_null_title_and_script_locale(self, db_client, auth_headers):
        site_id = await create_test_site(db_client, auth_headers)
        created = await db_client.post(
            f"/api/v1/sites/{site_id}/legal-documents/",
            headers=auth_headers,
            json={
                "kind": "privacy_policy",
                "locale": "zh-Hans-CN",
                "title": "隐私政策",
                "body_markdown": "内容",
            },
        )
        assert created.status_code == 201, created.text
        document = created.json()
        assert document["locale"] == "zh-Hans-CN"

        stale = await db_client.patch(
            f"/api/v1/sites/{site_id}/legal-documents/{document['id']}",
            headers=auth_headers,
            json={
                "title": "Updated",
                "expected_updated_at": "2020-01-01T00:00:00Z",
            },
        )
        assert stale.status_code == 409

        null_title = await db_client.patch(
            f"/api/v1/sites/{site_id}/legal-documents/{document['id']}",
            headers=auth_headers,
            json={
                "title": None,
                "expected_updated_at": document["updated_at"],
            },
        )
        assert null_title.status_code == 422

        duplicate = await db_client.post(
            f"/api/v1/sites/{site_id}/legal-documents/",
            headers=auth_headers,
            json={
                "kind": "privacy_policy",
                "locale": "ZH-hans-CN",
                "title": "隐私政策",
                "body_markdown": "内容",
            },
        )
        assert duplicate.status_code == 409
