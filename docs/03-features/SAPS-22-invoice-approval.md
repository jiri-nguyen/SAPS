---
id: "SAPS-22"
title: "SAPS-22 — Invoice approval"
status: approved         # draft | in-review | approved | deprecated
owner: "Claude Code (developer)"
reviewers: ["Solution Architect / Tech Lead (our company)"]
last_updated: 2026-12-15
related: [UC-04, UC-05, SCP-IN-06, SCP-IN-14, DEC-009, DEC-013, DEC-014, DEC-015, DEC-021, DEC-035, DEC-038, DEC-039, DEC-040, NFR-SEC-001, ADR-0007, ADR-0008, SAPS-19, SAPS-20, SAPS-21]
---

# SAPS-22 — Invoice approval

> **Note ([SAPS-54](SAPS-54-non-trade-po-checks.md), 2027-03-01):** only non-trade PO and non-PO invoices above the threshold
> wait for approval; trade PO invoices are posted without it ([DEC-071](../01-requirements/decision-log.md#dec-071)).

> **Note ([SAPS-55](SAPS-55-approval-routes.md), 2027-03-01):** an invoice goes through the levels of the company's approval route (up to 5, named approvers per level, Accounting Members or Managers). `decideInvoiceApproval` takes the `level`; an approval below the last level keeps the invoice in Pending approval at the next level; any Accounting Manager may decide as a fallback; nobody decides two levels. Without a route the default route applies: one level, any Accounting Manager, as described here.
> **Note ([SAPS-50](SAPS-50-non-po-review.md), 2027-03-01):** a non-PO invoice also waits for the Accounting Manager when it is more than
> 3 months old (DEC-075). The approval screen names the reasons (`approvalReasons`).
> **Note ([SAPS-49](SAPS-49-straight-through-posting.md), 2027-03-01):** an approval now sends the invoice to **Posting**
> (posted to the ERP), not to the final review; nobody is notified of the approval
> ([DEC-063](../01-requirements/decision-log.md#dec-063)). The rest of this spec is unchanged.

## 1. Summary
Invoices whose total amount (tax included) is above the approval threshold wait in status PendingApproval for an
Accounting Manager. The manager sees the invoice, its match result and any exceptions that an Accounting Member accepted
as is, and approves or rejects it. Approved invoices go to the final review ([SAPS-21](SAPS-21-final-result-review.md));
rejected invoices end in status Rejected.

| Item | Value |
|---|---|
| Linear | [SAPS-22](https://linear.app/jiringuyen/issue/SAPS-22) |
| Use cases | [UC-04 Approve invoice, UC-05 Reject invoice](../02-architecture/arc42/01-introduction-and-goals.md#use-cases) |
| Scope items | [SCP-IN-06, SCP-IN-14](../01-requirements/scope.md#31-functional-capabilities) |
| Target release | PoC demo 2027-02-22 (Linear milestone "PoC demo") |

## 2. Requirements

### 2.1 Business Rules
| ID | Rule | Source |
|---|---|---|
| BR-01 | An invoice needs approval when its total amount (tax included) is above the approval threshold stored on the invoice (`approvalThresholdApplied`). The status PendingApproval is set by matching ([SAPS-19](SAPS-19-invoice-matching.md) BR-12) or by accepting exceptions ([SAPS-20](SAPS-20-exception-handling.md) BR-06). | [DEC-009](../01-requirements/decision-log.md#dec-009), [DEC-015](../01-requirements/decision-log.md#dec-015) |
| BR-02 | The rule applies to all invoice types, including non-PO invoices. | [DEC-013](../01-requirements/decision-log.md#dec-013) |
| BR-03 | Only an Accounting Manager of the invoice's tenant can decide. Any Accounting Manager of the tenant can decide; the first decision wins. | [DEC-009](../01-requirements/decision-log.md#dec-009), [DEC-038](../01-requirements/decision-log.md#dec-038) |
| BR-04 | Approve → status PendingReview; Accounting Members get a `REVIEW_REQUESTED` notification. | [DEC-013](../01-requirements/decision-log.md#dec-013), [DEC-021](../01-requirements/decision-log.md#dec-021) |
| BR-05 | Reject → status Rejected, a final state. A comment is required. No notification is sent on rejection. | [DEC-014](../01-requirements/decision-log.md#dec-014), [DEC-040](../01-requirements/decision-log.md#dec-040) |
| BR-06 | The manager cannot change invoice data and cannot return the invoice for correction; the only alternative to approval is rejection. | [DEC-014](../01-requirements/decision-log.md#dec-014), [DEC-039](../01-requirements/decision-log.md#dec-039) |
| BR-07 | The approval screen shows the exceptions that were accepted as is (code, who accepted, when), so the manager knows which variances were accepted. | [DEC-035](../01-requirements/decision-log.md#dec-035) |
| BR-08 | Each decision is saved as an Approval and recorded as an InvoiceEvent (`APPROVE` or `REJECT`). | [data model](../02-architecture/data-model.md#approval) |
| BR-09 | Changing the approval threshold later does not change invoices already in PendingApproval; they keep the stored threshold. | [DEC-015](../01-requirements/decision-log.md#dec-015) |

### 2.2 Affected NFRs
| NFR | How this feature is affected |
|---|---|
| [NFR-SEC-001](../01-requirements/nfr.md#nfr-sec-001) | Only signed-in Accounting Managers can decide; role check in the SAPS API ([ADR-0008](../02-architecture/adr/0008-use-session-cookies-for-authentication.md)). |
| [NFR-USAB-001](../01-requirements/nfr.md#nfr-usab-001) | Approval screen in English. |

### 2.3 Out of Scope
- Several approval levels or amount-based approver chains (one threshold, one decision in the PoC).
- Delegation of approval rights; approval by email.
- Changing the threshold ([SAPS-28](https://linear.app/jiringuyen/issue/SAPS-28)); notification list and badges ([SAPS-24](https://linear.app/jiringuyen/issue/SAPS-24)).

## 3. Design

### 3.1 Affected Building Blocks
| Container | Change | Description |
|---|---|---|
| SAPS Web App | new | Approval queue (`status=PENDING_APPROVAL`: vendor, invoice number, total, type), the invoice page with the exceptions accepted as is (who and when), the decision made, and Approve / Reject (comment required); routes `#/approvals`, `#/approvals/{id}` |
| SAPS API | new | `decideInvoiceApproval`; role, tenant and status checks; next status; notifications |
| SAPS Database | modified | Writes Approval, Invoice status, InvoiceEvent, Notification |

### 3.2 Main Flow
```mermaid
sequenceDiagram
    autonumber
    actor Manager as Accounting Manager
    participant Web as SAPS Web App
    participant API as SAPS API
    participant DB as SAPS Database

    Manager->>Web: Open approval queue
    Web->>API: listInvoices status=PENDING_APPROVAL [HTTPS/JSON]
    API-->>Web: Invoice summaries
    Manager->>Web: Open an invoice
    Web->>API: getInvoice and downloadInvoiceFile [HTTPS]
    API-->>Web: Invoice with lines, accepted exceptions, file
    Manager->>Web: Approve, or reject with a comment
    Web->>API: decideInvoiceApproval [HTTPS/JSON]
    alt Rejected without comment
        API-->>Web: 422 problem+json
    else Valid request
        alt Approved
            API->>DB: Status PendingReview only if still PendingApproval, save Approval, record APPROVE, notify Accounting Members [SQL]
        else Rejected with comment
            API->>DB: Status Rejected only if still PendingApproval, save Approval, record REJECT [SQL]
        end
        alt Already decided by another manager, or status changed
            API-->>Web: 409 problem+json
        else Saved
            API-->>Web: 200 Invoice
        end
    end
```

### 3.3 Edge Cases & Error Handling
| ID | Case | Expected behavior | Response / signal |
|---|---|---|---|
| EC-01 | Two managers decide the same invoice at the same time | Conditional update on status PendingApproval; the first wins | Second: `409` |
| EC-02 | Reject without a comment | Refused | `422` |
| EC-03 | Accounting Member calls `decideInvoiceApproval` | Refused (role) | `403` (DS-19) |
| EC-04 | Invoice not in PendingApproval | Refused | `409` |
| EC-05 | Threshold changed after the invoice entered PendingApproval | Invoice still needs approval (BR-09) | — |
| EC-06 | Non-PO invoice above the threshold after the Accounting Member accepted EX2 | Normal approval (BR-02) | DS-08 |
| EC-07 | Approve without a comment | Allowed; the comment is optional when approving | `200` |
| EC-08 | Comment longer than 1000 characters, unknown decision, unknown field | Refused by the schema | `400` |

**Order of checks:** invoice exists in the caller's tenant (`404`) → status (`409`) → comment (`422`).

### 3.4 API Changes
Contract 0.4.2: the decision response carries the invoice's `ETag` like the other `Invoice` responses (additive). Uses operations of [saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml):

| operationId | Method & path | Change | Breaking | Spec |
|---|---|---|---|---|
| `listInvoices` | GET /v1/invoices?status=PENDING_APPROVAL | none | No | [saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml) |
| `getInvoice`, `downloadInvoiceFile` | GET /v1/invoices/{invoiceId}, …/file | none | No | ″ |
| `decideInvoiceApproval` | POST /v1/invoices/{invoiceId}/approval | `ETag` header on `200` | No | ″ |

### 3.6 Data Model Changes
None. Uses [Approval](../02-architecture/data-model.md#approval), Invoice `status` / `requires_approval` / `approval_threshold_applied`, InvoiceEvent, Notification.

### 3.7 Security & Permissions
- Roles: Accounting Manager decides; Accounting Members can read the invoice but not decide.
- Authorization check: SAPS API — role (`x-roles`), tenant of the session's user ([ADR-0007](../02-architecture/adr/0007-prepare-data-model-for-tenants.md)), status.
- CSRF: `Origin` check ([ADR-0008](../02-architecture/adr/0008-use-session-cookies-for-authentication.md)).
- Audit: Approval row (decision, comment, decided by, decided at) and InvoiceEvent.

### 3.9 Observability
- Logs: `invoice_approved`, `invoice_rejected_by_manager` (IDs only).
- Events: `APPROVE` and `REJECT` with `decision` and `comment` in the details; `actor` is shown by display name.

## 4. Rollout & Rollback
1. Deploy SAPS API and SAPS Web App with `docker compose up -d --build`.

**Rollback:** revert the pull request and recreate the local stack.

## 5. Test Scenarios
| ID | Scenario | Level | Covers |
|---|---|---|---|
| TS-01 | Approve → PendingReview, Approval saved, Accounting Members notified | Integration | BR-04, BR-08 |
| TS-02 | Reject with comment → Rejected; without comment → 422 | Integration | BR-05, EC-02 |
| TS-03 | Two managers decide at the same time → one 200, one 409 | Integration | BR-03, EC-01 |
| TS-04 | Member cannot decide (403); decision on an invoice not in PendingApproval (409) | Integration | EC-03, EC-04 |
| TS-05 | Threshold change does not affect invoices already waiting | Integration | BR-09, EC-05 |
| TS-06 | Approval screen lists accepted exceptions with who and when | E2E | BR-07 |
| TS-07 | Demo scenarios DS-03, DS-08, DS-16, DS-19 | E2E | [Test Strategy §11](../05-testing/test-strategy.md#11-poc-demo-acceptance) |

## 6. Decisions
| Decision | Rationale | ADR |
|---|---|---|
| No assignment of approvals to a specific manager | One shared approval queue, like the exception queue (DEC-016) | — |
| Conditional status update instead of ETag for the decision | The decision does not change invoice data; only the status transition must be unique | — |
| The status check runs under the invoice row lock | The second of two managers deciding at once waits, then sees the new status and gets `409` (EC-01); no extra column or retry | [ADR-0004](../02-architecture/adr/0004-process-invoices-in-background-worker.md) |
| A rejection stores the comment as the invoice's `rejected_reason` | The rejection reason is visible in the same field for every rejection, whoever rejects (DEC-014) | — |
| The approval queue shows vendor, number, total and type; accepted exceptions are shown on the invoice page | Queue rows come from `listInvoices`, which lists open exceptions only; the accepted ones are resolved exceptions of the invoice | — |

## 7. Open Questions
| # | Question | Asked to | Due | Status |
|---|---|---|---|---|
| Q1 | With several Accounting Managers, can any of them decide, the first decision being final? Proposal: yes. | Product Owner (Customer) | next meeting | answered → [MTG-20261211](../01-requirements/meetings/2026-12-11-approval-review-rules.md) R1 |
| Q2 | Should the manager be able to return an invoice for correction (back to Exception) instead of rejecting it? Proposal: not in the PoC; reject only. | Product Owner (Customer) | next meeting | answered → [MTG-20261211](../01-requirements/meetings/2026-12-11-approval-review-rules.md) R2 |
| Q3 | Should anyone be notified when an invoice is rejected (by the manager or at final review)? Proposal: no notification in the PoC; the status is visible in the invoice list. | Product Owner (Customer) | next meeting | answered → [MTG-20261211](../01-requirements/meetings/2026-12-11-approval-review-rules.md) R3 |

## 8. Documentation Checklist
- [ ] Release notes entry prepared
