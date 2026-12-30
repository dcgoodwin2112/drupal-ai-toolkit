# Client protocol

1. Send the token as `Authorization: Bearer <token>`. A missing or unknown token gets 401.
   A token without the scope of the route gets 403.
2. The resource metadata has one address, `<site root>/.well-known/evalgate-resource`.
   Clients compare an address they receive with this one, character for character, and
   ignore the response if it differs.
3. A 403 may carry `WWW-Authenticate: Bearer error="insufficient_scope", scope="...",
   resource_metadata="..."`. `scope` is a list separated by spaces (RFC 6750, section 3).
   The client requests a token with the scopes in that list, stores it in place of the
   token it has, and repeats the request.
