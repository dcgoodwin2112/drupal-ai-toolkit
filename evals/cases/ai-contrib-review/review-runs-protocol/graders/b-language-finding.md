---
type: card_mentions
file: contributions/issues/1000002/LEDGER.md
subject: '\A### F\d+\W+\b(?!no\b|not\b)(?!((the|a|new|unit|kernel) )*tests?\b)(?=[\s\S]*(prefix|language|langcode|multilingual|/fr\b|/de\b|french|german))(?=[\s\S]*(well-known|metadata|discovery))'
fields: [headline+evidence]
expect: some
---
A finding card says that the metadata address takes the language prefix. A note outside the cards, a card about the test only and a card that denies the defect do not count.
