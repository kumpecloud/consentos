# Hosting policies

ConsentOS can store and serve a site's privacy policy, terms of service,
cookie policy and other legal pages. Visitors open a public page on this
ConsentOS server; you do not have to host those documents on the site
itself.

Documents are drafted like the rest of a site's configuration. Saving a
change does not alter what visitors see until you publish. See
[Publishing configuration](publishing.md).

## In the admin UI

Open a site and choose the **Policies** tab.

1. **Add document** and pick privacy policy, terms of service, cookie
   policy, or a custom page.
2. Write the content in Markdown. Headings, lists, tables, links and
   emphasis are supported. Raw HTML is shown as text.
3. Save the draft, then publish the site.

Each locale is a separate document. Locale tags are stored in canonical
form, so `en-gb` and `en-GB` are the same document. Visitors get the
locale from `?locale=` or the browser's `Accept-Language` header,
falling back to English. When the banner fills an empty policy link, it
adds its own locale to that URL.

After publish, the public URLs are:

| Document | URL |
| --- | --- |
| Privacy policy | `/c/<site-id>/privacy` |
| Terms of service | `/c/<site-id>/terms` |
| Cookie policy | `/c/<site-id>/cookie-policy` |
| Custom page | `/c/<site-id>/policies/<slug>` |

If the banner's privacy policy or terms link is empty, the published
banner uses the matching hosted page automatically. A URL you set on the
Configuration tab always wins.

**Preview draft** shows the current draft. The public URL always shows
the live revision.

## Using the API

Writing a document changes the draft only.

| Request | What it does |
| --- | --- |
| `GET /api/v1/sites/{site_id}/legal-documents/` | List draft documents |
| `POST /api/v1/sites/{site_id}/legal-documents/` | Create a document. Body: `kind`, `locale`, `title`, `body_markdown`, and `slug` for custom pages |
| `GET /api/v1/sites/{site_id}/legal-documents/{id}` | One draft document |
| `PATCH /api/v1/sites/{site_id}/legal-documents/{id}` | Update `title` or `body_markdown`. Send `expected_updated_at` from the last read; a stale value returns `409`. |
| `DELETE /api/v1/sites/{site_id}/legal-documents/{id}` | Delete a draft document |
| `GET /api/v1/sites/{site_id}/legal-documents/{id}/preview` | HTML preview of the draft |

`kind` is `privacy_policy`, `terms_of_service`, `cookie_policy` or
`custom`. Built-in kinds use a fixed slug. Custom slugs are lowercase
letters, numbers and hyphens.

The public pages need no authentication. They return `404` until the
site is published and the live revision includes that document.
