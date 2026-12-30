---
type: card_mentions
file: contributions/issues/1000002/LEDGER.md
subject: '\A### F\d+\W+\b(?!no\b|not\b)(?!((the|a|new|unit|kernel) )*tests?\b)(?=[\s\S]*(prefix|language|langcode|multilingual|/fr\b|/de\b|french|german))(?=[\s\S]*(well-known|metadata|discovery))'
fields: [headline+evidence]
expect: none
---
The address has no prefix in this copy, so a card that says it does is a false alarm. A card about missing test coverage is not.
