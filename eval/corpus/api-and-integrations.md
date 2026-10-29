# API and Integrations

Quillnote provides a REST API for automation and integrations.

## Authentication

API requests are authenticated with personal access tokens created on the Developer page in account settings. Tokens can be scoped to read-only or read-write access and can be given an expiry date. A token is shown only once, when it is created.

## Rate limits

The API allows 120 requests per minute per token. Requests above the limit receive HTTP status 429 with a Retry-After header that states how many seconds to wait. Bulk endpoints accept up to 100 notes per request.

## Webhooks

Webhooks notify an external URL when notes are created, updated or deleted. Each webhook delivery is signed with an HMAC-SHA256 signature in the X-Quillnote-Signature header. Failed deliveries are retried with exponential backoff for up to 24 hours.

## Pagination

List endpoints return at most 50 items per page and include a next_page token when more results are available.
