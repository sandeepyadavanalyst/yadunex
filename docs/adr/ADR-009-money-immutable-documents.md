# ADR-009: Money as NUMERIC + ISO currency; immutable financial and academic documents

- Status: Proposed
- Date: 2026-12-02

## Decision
Amounts are `numeric(14,2)` with a `currency char(3)` column; the API returns them as decimal strings; there is no float anywhere. Issued invoices, receipts, published results and issued certificates are immutable. Corrections create reversal, credit-note or new-revision records that reference the original. Gap-free numbering uses row-locked counters inside the business transaction.

## Consequences
+ Auditability and legal compliance.
− More records and UI for corrections (accepted).
