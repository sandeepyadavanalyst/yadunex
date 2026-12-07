# ADR-016: Launch market India (Maharashtra first)

- Status: **Accepted** (2026-12-07, DEC-010, approved by the user)
- Date: 2026-12-07
- Resolves: `docs/00` open decision D1; `docs/01` assumption A1

## Decision
YADUNEX launches in India, starting with institutes in Maharashtra (Maharashtra State Board, CBSE, junior colleges, affiliated degree colleges, coaching institutes).

## Implications (each tracked separately)
| Area | Implication | Decision |
|---|---|---|
| Privacy | Digital Personal Data Protection Act 2023 and Rules, including children's data; external legal review | DEC-023 |
| Hosting | Production and DR data in Indian cloud regions | DEC-011 |
| Payments | Indian payment gateways; INR | DEC-012 |
| Tax | GST on SaaS invoices; e-invoicing only if thresholds apply (finance to confirm) | — |
| SMS | DLT-registered templates and sender headers | DEC-019 |
| Languages | English, Marathi, Hindi | DEC-020 |
| Academic | Board and university templates for Maharashtra first | DEC-015 (approved) |

## Consequences
+ Focused compliance and integration scope; multi-currency/global jurisdiction packs deferred.
− Expansion beyond India later needs jurisdiction packs (design keeps them as configuration).
