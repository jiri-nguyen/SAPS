---
id: "SAPS-50"
title: "SAPS-50 — Human review of non-PO invoices"
status: approved         # draft | in-review | approved | deprecated
owner: "Claude Code (developer)"
reviewers: ["Solution Architect / Tech Lead (our company)"]
last_updated: 2027-03-01
related: [MTG-20270301-14, SCP-IN-16, SCP-IN-06, SCP-IN-09, DEC-006, DEC-010, DEC-015, DEC-035, DEC-063, DEC-064, DEC-067, DEC-071, DEC-073, DEC-074, DEC-075, DEC-076, NFR-MAINT-001, ADR-0001, ADR-0013, SAPS-20, SAPS-22, SAPS-48, SAPS-49, SAPS-54]
---

# SAPS-50 — Human review of non-PO invoices

> **Note ([SAPS-48](SAPS-48-mulesoft-erp-integration.md), 2027-03-01):** the accounting values come through the MuleSoft MCP Tools
> in Docker Compose and are cached per company for `ACCOUNTING_VALUES_CACHE_SECONDS`. When the ERP cannot be reached,
> `getAccountingValues`, and `updateInvoice` or `resolveInvoiceExceptions` when they check a GL account or cost center, answer `503`
> and save nothing; the Web App shows "The ERP cannot be reached. Try again in a few minutes." (SAPS-48 BR-06).

## 1. Summary
A non-PO invoice is extracted and then reviewed by an Accounting Member, who corrects the fields and enters a **GL account**
and a **cost center** per line ([DEC-074](../01-requirements/decision-log.md#dec-074)). **Confirm review** closes the review
without re-running the workflow ([DEC-076](../01-requirements/decision-log.md#dec-076)). The invoice then goes to the
Accounting Manager when its total is above the approval threshold or it is more than 3 months old
([DEC-075](../01-requirements/decision-log.md#dec-075)); otherwise it is posted. The posting carries the accounting
assignment.

| Item | Value |
|---|---|
| Linear | [SAPS-50](https://linear.app/jiringuyen/issue/SAPS-50) |
| Use cases | UC-03 Handle exception, UC-04 Approve invoice ([§1](../02-architecture/arc42/01-introduction-and-goals.md#use-cases)) |
| Scope items | [SCP-IN-16](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-06](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-09](../01-requirements/scope.md#32-integrations) |
| Target release | Phase 2 demo 2027-08-30 |

## 2. Requirements

### 2.1 Business Rules
| ID | Rule | Source |
|---|---|---|
| BR-01 | **Review step.** A non-PO invoice raises EX2 as today ([SAPS-19](SAPS-19-invoice-matching.md) BR-04). In the exception queue an Accounting Member claims it, corrects the header and line fields (SAPS-20) and enters per line a GL account and a cost center. | DEC-074 |
| BR-02 | **Accounting assignment.** GL account and cost center are chosen from the company's valid values, read through the ERP Data Port (dummy ERP data until SAPS-48). They can be saved incomplete during the review; a value that is not in the company's list is refused (`422`). They are not matching fields: saving them does not re-match. They exist only on lines of non-PO invoices; on a PO invoice they are refused. | DEC-074, DEC-067 |
| BR-03 | **Confirm review.** For an invoice of type non-PO with EX2 open, `resolveInvoiceExceptions` is the confirmation. It is refused (`422`, every problem named) unless the invoice date is set and every line has a valid GL account and cost center. Other open exceptions follow the rules of DEC-035 (EX9 may be accepted with it; EX1 cannot remain open: the type is only non-PO once lines exist). | DEC-074, DEC-035 |
| BR-04 | **No re-run.** The confirmation resolves the open exceptions (with their fingerprints, SAPS-49 BR-05) and decides the next status at once, without `rematch_invoice`. A correction of the vendor or the invoice number before the confirmation still re-matches when it is saved (DEC-010), which repeats the duplicate check. | DEC-076 |
| BR-05 | **Manager review.** At the confirmation the invoice needs the Accounting Manager when: the total amount is above the current approval threshold (or missing) → reason `ABOVE_THRESHOLD`; the invoice date is before today minus 3 calendar months in the company's time zone (SAPS-54 BR-03) → reason `DELAYED_INVOICE`. Any reason → Pending approval, the Accounting Managers are notified. No reason → Posting and `post_invoice`. The reasons and the threshold used are stored on the invoice. | DEC-075, DEC-071, DEC-073 |
| BR-06 | **Reasons for the manager.** The invoice shows its approval reasons; the approval screen names them ("Total above the approval threshold", "Invoice more than 3 months old"). PO invoices that wait for approval get the reason `ABOVE_THRESHOLD` from matching. | DEC-075 |
| BR-07 | **Approval and posting.** The Accounting Manager approves or rejects as today (SAPS-22); an approval → Posting. The posting request carries the GL account and the cost center of every line. | DEC-075, DEC-064, ADR-0013 |
| BR-08 | **Labels.** For a non-PO invoice with EX2 open the action reads **Confirm review**; for other invoices it stays **Accept as is**. | DEC-074 |

### 2.2 Affected NFRs
| NFR | How this feature is affected |
|---|---|
| [NFR-MAINT-001](../01-requirements/nfr.md#nfr-maint-001) | The valid GL accounts and cost centers come through the ERP Data Port; the MuleSoft adapter (SAPS-48) replaces the dummy list. |

### 2.3 Out of Scope
- Splitting one line over several GL accounts or cost centers; tax codes; other account assignment objects.
- Automated checks of non-PO invoices (DEC-074).
- Defaults for the GL account per vendor (a later improvement).

## 3. Design

### 3.1 Affected Building Blocks
| Container | Change | Description |
|---|---|---|
| SAPS API | modified | `GET /v1/accounting-values`; GL account and cost center on lines; the confirmation of non-PO invoices decides Pending approval or Posting and queues `post_invoice` |
| SAPS Worker | modified | Matching stores the approval reason `ABOVE_THRESHOLD`; the posting request carries the assignment |
| SAPS Web App | modified | GL account and cost center columns (selects) in the correction form of non-PO invoices; "Confirm review"; approval reasons |
| SAPS Database | modified | `invoice_line.gl_account`, `invoice_line.cost_center`, `invoice.approval_reasons` (migration 0014) |
| ERP Data Port, Dummy ERP Adapter | modified | `get_accounting_values(company_code)`; fixture `fixtures/master/erp/accounting.json`, listed for every demo company in `companies.json` |

### 3.2 Main Flow
```mermaid
sequenceDiagram
    autonumber
    actor Member as Accounting Member
    participant FE as SAPS Web App
    participant API as SAPS API
    participant ERP as Dummy ERP Adapter
    participant DB as SAPS Database
    participant Broker as SAPS Message Broker

    Member->>FE: Claim the non-PO invoice (EX2), open Correct data
    FE->>API: GET /v1/accounting-values [HTTPS]
    API->>ERP: get_accounting_values(company)
    ERP-->>API: GL accounts, cost centers
    Member->>FE: Correct fields, choose GL account and cost center per line, Save
    FE->>API: PATCH /v1/invoices/{id} [HTTPS]
    API->>DB: Lines saved, no re-match [SQL]
    Member->>FE: Confirm review
    FE->>API: POST /v1/invoices/{id}/resolution [HTTPS]
    API->>DB: Lock, check date and assignment, resolve EX2 [SQL]
    alt Above the threshold or more than 3 months old
        API->>DB: Pending approval, reasons, notify managers [SQL]
    else Otherwise
        API->>DB: Posting [SQL]
        API->>Broker: post_invoice [Redis]
    end
    API-->>FE: 200, the invoice
```

### 3.3 Edge Cases & Error Handling
| ID | Case | Expected behavior | Response / signal |
|---|---|---|---|
| EC-01 | Confirm without an invoice date or with a line missing its GL account or cost center | Refused; every missing item named | `422` |
| EC-02 | GL account or cost center not in the company's list | Refused at save and at the confirmation | `422` field error `lines[i].glAccount` |
| EC-03 | GL account sent for a PO invoice line | Refused | `422` |
| EC-04 | Total exactly at the threshold, invoice dated exactly today minus 3 months | No manager review (strictly above / strictly before) | Posting |
| EC-05 | Both reasons | Pending approval with both reasons | — |
| EC-06 | Non-PO invoice with EX2 and EX9 (duplicate) | The confirmation accepts both (EX9 may be accepted, DEC-035) | — |
| EC-07 | The vendor or invoice number is corrected after the assignment was entered | Re-match on save: EX2 again (open), the assignment stays on the lines | 202 |
| EC-08 | Sending `post_invoice` fails after the commit | Stays in Posting; the sweeper re-sends (SAPS-49 BR-12) | Log `posting_not_sent` |
| EC-09 | The company has no accounting values | The form shows an empty list; the confirmation is refused (EC-01) | `422` |
| EC-10 | Invoice in Pending review / Exception from before this feature | Unchanged; a non-PO invoice still in Exception is confirmed with the new rules | — |

### 3.4 API Changes
Contract version 0.11.0 → **0.12.0** ([saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml)). No breaking change
for PO invoices.

| operationId | Method & path | Change | Breaking | Spec |
|---|---|---|---|---|
| getAccountingValues | GET /v1/accounting-values | **New**, both roles: `{glAccounts: [{code, name}], costCenters: [{code, name}]}` of the user's company | No | saps-api.openapi.yaml |
| getInvoice, updateInvoice | /v1/invoices/{invoiceId} | `InvoiceLine.glAccount`, `costCenter` (string ≤ 20, null); `InvoiceLineUpdate` the same; `Invoice.approvalReasons` (array of `ABOVE_THRESHOLD`, `DELAYED_INVOICE`) | No | saps-api.openapi.yaml |
| resolveInvoiceExceptions | POST /v1/invoices/{invoiceId}/resolution | Non-PO invoice with EX2: `200` with `PENDING_APPROVAL` or `POSTING` (no re-run); `422` when the review is incomplete. PO invoices unchanged (`202`, `MATCHING`) | No (new behavior for non-PO only) | saps-api.openapi.yaml |

### 3.6 Data Model Changes
| Entity | Change | Migration | Backward compatible |
|---|---|---|---|
| [InvoiceLine](../02-architecture/data-model.md#invoiceline) | `gl_account` string(20) null, `cost_center` string(20) null | `0014_non_po_review` | Yes |
| [Invoice](../02-architecture/data-model.md#invoice) | `approval_reasons` JSONB null (list of reason codes) | same | Yes |
| Invoice lifecycle | Exception → Pending approval and Exception → Posting again, for the confirmation of a non-PO invoice | — | — |
| [External entities §4.2](../02-architecture/data-model.md#42-external-entities-read-through-ports-not-stored) | GLAccount (code, name), CostCenter (code, name) per company | — | — |

### 3.7 Security & Permissions
- Roles: the claimant (Accounting Member) enters the assignment and confirms; both roles read the accounting values.
- Authorization check: as `updateInvoice` and `resolveInvoiceExceptions` (claim, ETag).
- Sensitive data: GL accounts and cost centers are Internal; not logged per line.
- Audit: `UPDATE` events list changed assignments like other line fields; `RESOLVE` details add `"review": true` and the reasons.

### 3.8 Configuration & Feature Flags
None. Fixtures:
- `fixtures/master/erp/accounting.json` with synthetic GL accounts and cost centers; `companies.json` lists `master/erp/*.json`
  for every demo company.
- DS-08 (non-PO, 450 USD) keeps its result: Exception (EX2); after the review → Pending approval (`ABOVE_THRESHOLD`).
- New scenarios: DS-29 non-PO below the threshold → confirmed → Posted; DS-30 non-PO below the threshold, dated more than
  3 months before the demo → Pending approval (`DELAYED_INVOICE`).

### 3.9 Observability
- Log `non_po_review_confirmed` with the invoice ID, the next status and the reasons.

## 4. Rollout & Rollback
1. Migration 0014 adds nullable columns; code, fixtures and contract are released together.
2. Non-PO invoices already in Exception are confirmed with the new rules.

**Rollback:** the downgrade drops the columns; invoices confirmed meanwhile keep their status; their assignment is lost.

## 5. Test Scenarios
| ID | Scenario | Level | Covers |
|---|---|---|---|
| TS-01 | Next status of a confirmed non-PO invoice: threshold, delayed date, both, neither, the bounds | Unit | BR-05, EC-04, EC-05 |
| TS-02 | Confirmation checks: invoice date, assignment per line, invalid values, PO invoice refused | Unit / Integration | BR-02, BR-03, EC-01 – EC-03 |
| TS-03 | Confirm → Posting and `post_invoice`, no `rematch_invoice`; confirm → Pending approval with reasons, managers notified | Integration | BR-04, BR-05 |
| TS-04 | Approve → Posting; the posting request carries the assignment | Integration | BR-07 |
| TS-05 | `getAccountingValues` per company (RLS, roles) | Integration | BR-02 |
| TS-06 | Matching stores `ABOVE_THRESHOLD` for a non-trade PO invoice waiting for approval | Unit | BR-06 |
| TS-07 | Web App: selects in the form for non-PO lines only, "Confirm review", the reasons on the approval screen | Unit (Vitest) | BR-06, BR-08 |
| TS-08 | CI smoke: DS-08 review → Pending approval → approve → Posted; DS-29 → Posted; DS-30 → Pending approval (delayed) | E2E | all |

## 6. Decisions
| Decision | Rationale | ADR |
|---|---|---|
| The confirmation stays `resolveInvoiceExceptions`, with a non-PO branch | One action in the exception queue; the Web App changes only the label | — |
| Assignment saved through `updateInvoice`, checked again at the confirmation | Members can save their work in steps; the confirmation is the gate | — |
| Accounting values through the ERP Data Port, read by the SAPS API | The Web App needs the list for its selects; same port as the worker, replaced by MuleSoft later | [ADR-0001](../02-architecture/adr/0001-isolate-extraction-and-erp-behind-ports.md) |
| Reasons stored on the invoice at the decision | The manager sees why the invoice waits, also after the threshold changed | — |

## 7. Open Questions
None. The Product Owner's answers are in [MTG-20270301-14](../01-requirements/meetings/2027-03-01-non-po-review.md).

## 8. Documentation Checklist
- [x] API spec updated (`api/*.yaml`, 0.12.0)
- [x] Data model: InvoiceLine, Invoice, lifecycle, §4.2
- [x] Glossary: GL account, Cost center, Accounting assignment, Confirm review, Approval reason
- [x] SAPS-20, SAPS-22, SAPS-49 notes
- [x] Test strategy: DS-08 updated, DS-29, DS-30
- [x] Developer Guide: how to review a non-PO invoice
