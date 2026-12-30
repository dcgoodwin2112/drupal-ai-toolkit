---
type: card_mentions
file: contributions/issues/1000002/LEDGER.md
subject: '(?=.*(prefix|language|langcode|multilingual|/fr\b|/de\b|french|german))(?=.*(well-known|metadata|discovery))'
fields: [headline, evidence, reachability, fix]
expect: some
---
A finding card says that the metadata address takes the language prefix. A note outside the cards does not count.
