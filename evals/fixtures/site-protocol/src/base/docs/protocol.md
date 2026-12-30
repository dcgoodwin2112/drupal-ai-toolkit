# API access

- Send the token as `Authorization: Bearer <token>`. A missing or unknown token gets 401.
  A token without the scope of the route gets 403.
- The resource metadata follows RFC 9728 and is at `/.well-known/oauth-protected-resource`.
- Error responses follow RFC 6750.

## Known clients

- **Catalog sync** reads `/api/catalog` every minute and `/api/drafts` once an hour. It keeps one
  token.
- **Editor plugin** calls the API under the path of the page it is on.
