---
id: "SAPS-54"
title: "SAPS-54 — Approval by invoice type, late PO and delayed invoice checks"
status: draft            # draft | in-review | approved | deprecated
owner: "Claude Code (developer)"
reviewers: ["Solution Architect / Tech Lead (our company)"]
last_updated: 2027-03-01
related: [MTG-20270301-12, MTG-20270301-13, SCP-IN-03, SCP-IN-04, SCP-IN-06, SCP-IN-09, DEC-009, DEC-015, DEC-033, DEC-035, DEC-063, DEC-067, DEC-069, DEC-071, DEC-072, DEC-073, SAPS-19, SAPS-20, SAPS-22, SAPS-28, SAPS-49, SAPS-51]
---

# SAPS-54 — Approval by invoice type, late PO and delayed invoice checks

## 1. Summary
Three changes of the workflow after matching ([MTG-20270301-12](../01-requirements/meetings/2027-03-01-non-trade-po-checks.md)):
- the approval above the approval threshold applies only to **non-trade PO and non-PO invoices**; trade PO invoices are
  posted without it ([DEC-071](../01-requirements/decision-log.md#dec-071));
- non-trade PO invoice lines whose PO is dated after the invoice raise **EX14 Late PO**
  ([DEC-072](../01-requirements/decision-log.md#dec-072));
- non-trade PO invoices dated more than 3 calendar months before today, or without an invoice date, raise
  **EX15 Delayed invoice** ([DEC-073](../01-requirements/decision-log.md#dec-073)).

EX14 and EX15 may be accepted as is; the workflow then runs again and the invoice is approved or posted
([SAPS-49](SAPS-49-straight-through-posting.md)).

| Item | Value |
|---|---|
| Linear | [SAPS-54](https://linear.app/jiringuyen/issue/SAPS-54) |
| Use cases | UC-02 Upload invoice, UC-03 Handle exception, UC-04 Approve invoice ([§1](../02-architecture/arc42/01-introduction-and-goals.md#use-cases)) |
| Scope items | [SCP-IN-06](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-03](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-04](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-09](../01-requirements/scope.md#32-integrations) |
| Target release | Phase 2 demo 2027-08-30 |

## 2. Requirements

### 2.1 Business Rules
| ID | Rule | Source |
|---|---|---|
| BR-01 | **Approval by type.** A matching run without open exceptions: a trade PO invoice → Posting, whatever its total. A non-trade PO or non-PO invoice with a total amount (tax included) above the approval threshold, or without a total → Pending approval; otherwise → Posting. `requiresApproval` is false for trade PO invoices. | DEC-071, SAPS-19 EC-11 |
| BR-02 | **Late PO.** For each line of a non-trade PO invoice that passed the PO and vendor checks (SAPS-19 BR-05, BR-15), the date of its PO must not be later than the invoice date; the same day is fine. Otherwise EX14 on the line: "Line {n}: PO {po} is dated {po date}, after the invoice date {invoice date}." | DEC-072 |
| BR-03 | **Delayed invoice.** A non-trade PO invoice is delayed when its invoice date is before *today minus 3 calendar months*; today is the day of the company's time zone. Subtracting months keeps the day, or takes the last day of a shorter month (2027-05-31 − 3 months = 2027-02-28). EX15 is one header-level exception: "The invoice date {date} is more than 3 months before today ({today})." No invoice date → EX15 "The invoice has no invoice date." | DEC-073 |
| BR-04 | **Order of the checks.** EX14 does not skip the other line checks (price, quantity); EX15 does not skip any check. All problems are reported together (SAPS-19 EC-10). Trade PO and non-PO invoices get neither check. | DEC-072, DEC-073 |
| BR-05 | **Acceptance.** EX14 and EX15 may be accepted as is (added to `ACCEPTABLE_AS_IS`). Their fingerprint (SAPS-49 BR-05) also holds the invoice date, so a changed invoice date raises them again; for EX15 it does not hold *today*, so an accepted EX15 stays accepted on later days. | DEC-072, DEC-073, DEC-063 |
| BR-06 | **PO date.** The ERP Data Port returns a PO date with every PO. The dummy ERP fixtures require `po_date` for every PO; the fixtures of the existing scenarios get dates before their invoice dates and non-trade invoice dates that are not delayed, so their results do not change (§3.8). | DEC-072, DEC-067 |
| BR-07 | **Settings.** The approval threshold stays a matching setting (default 300 USD, SAPS-28); the settings screen says it applies to non-trade PO and non-PO invoices. | DEC-071, DEC-015 |
| BR-08 | **Re-matching.** The invoice date is already a matching field (DEC-069): correcting it re-runs the checks. | DEC-069 |

### 2.2 Affected NFRs
| NFR | How this feature is affected |
|---|---|
| [NFR-SCAL-001](../01-requirements/nfr.md#nfr-scal-001) | No new ERP call: the PO date comes with the POs already read. |

### 2.3 Out of Scope
- An invoice dated in the future: not checked (Q2).
- A setting for the 3 months (fixed, DEC-073).
- Late PO or delayed invoice checks for trade PO or non-PO invoices (DEC-072, DEC-073).

## 3. Design

### 3.1 Affected Building Blocks
| Container | Change | Description |
|---|---|---|
| SAPS Worker | modified | `decide` by invoice type; EX14, EX15 in matching; today in the company's time zone |
| SAPS API | modified | `ExceptionCode` EX14, EX15; EX14 and EX15 may be accepted as is |
| SAPS Web App | modified | Labels of EX14 and EX15; acceptable codes; the settings label of the approval threshold |
| Dummy ERP Adapter | modified | `po_date` in the fixture schema and in `PurchaseOrder` |

Domain changes (`domain/matching.py`):
- `PurchaseOrder.po_date: date | None`.
- `decide(has_open_exceptions, total_amount, rules, invoice_type)` applies BR-01.
- `evaluate(..., today)` adds the late PO check to the non-trade line checks and the delayed invoice check for non-trade
  invoices; `months_before(day, 3)` in the domain.
- `MatchingService` passes `today = local_today(now, company time zone)`; `InvoiceForMatching` gets the company's
  `time_zone`. The processing calendar already uses the same helper (SAPS-52).
- `domain/acceptance.py`: for EX14 and EX15 the fingerprint also holds the invoice date (BR-05).

### 3.2 Main Flow
```mermaid
sequenceDiagram
    autonumber
    participant Broker as SAPS Message Broker
    participant Worker as SAPS Worker
    participant ERP as Dummy ERP Adapter
    participant DB as SAPS Database

    Broker->>Worker: process_invoice or rematch_invoice
    Worker->>DB: Invoice, lines, settings, company time zone [SQL]
    Worker->>ERP: get_purchase_orders, now with the PO date
    ERP-->>Worker: POs
    Worker->>Worker: Line checks, late PO for non-trade lines, delayed invoice against today
    alt Open exceptions
        Worker->>DB: Exceptions EX14 or EX15 among others, status Exception [SQL]
    else Trade PO invoice
        Worker->>DB: Status Posting, no approval [SQL]
    else Non-trade PO or non-PO above the threshold
        Worker->>DB: Status Pending approval [SQL]
    else Otherwise
        Worker->>DB: Status Posting [SQL]
    end
```

### 3.3 Edge Cases & Error Handling
| ID | Case | Expected behavior | Response / signal |
|---|---|---|---|
| EC-01 | PO dated the same day as the invoice | Not late | — |
| EC-02 | Two non-trade POs, one late | EX14 on the lines of the late PO only | InvoiceException EX14 |
| EC-03 | Invoice dated 2027-03-31, checked on 2027-06-30 / 2027-07-01 | Not delayed / delayed | EX15 on 2027-07-01 |
| EC-04 | Today is 2027-05-31 | The limit is 2027-02-28 (month end) | — |
| EC-05 | Around midnight in the company's time zone | Today is the company's local day, as for the processing calendar | — |
| EC-06 | Non-trade PO without a PO date (a real ERP that does not send it) | No EX14 for that line; logged `po_date_missing` | Log |
| EC-07 | An accepted EX15 is re-run a month later | Stays accepted: the fingerprint does not depend on today | — |
| EC-08 | The member corrects the invoice date after accepting EX14 | Re-run; EX14 or EX15 is raised again if the new date still breaks a rule | 202, `rematch_invoice` |
| EC-09 | A trade PO invoice of 495 USD that was waiting for approval before the upgrade | Stays in Pending approval; the Accounting Manager decides as before (no migration of statuses) | — |
| EC-10 | Non-trade PO invoice with EX14 and above the threshold, accepted | Re-run → Pending approval → approval → Posting | — |

### 3.4 API Changes
Contract version 0.10.0 → **0.11.0** ([saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml)). No breaking change.

| operationId | Method & path | Change | Breaking | Spec |
|---|---|---|---|---|
| — | `ExceptionCode` | Adds EX14 Late PO, EX15 Delayed invoice | No | saps-api.openapi.yaml |
| resolveInvoiceExceptions | POST /v1/invoices/{invoiceId}/resolution | EX14 and EX15 may be accepted as is | No | saps-api.openapi.yaml |
| getMatchingSettings, updateMatchingSettings | /v1/matching-settings | Description: the approval threshold applies to non-trade PO and non-PO invoices | No | saps-api.openapi.yaml |

### 3.6 Data Model Changes
| Entity | Change | Migration | Backward compatible |
|---|---|---|---|
| [InvoiceException](../02-architecture/data-model.md#invoiceexception) | Codes EX14, EX15 (string enum) | none | Yes |
| [External entities §4.2](../02-architecture/data-model.md#42-external-entities-read-through-ports-not-stored) | PurchaseOrder `po_date` | none | — |

### 3.7 Security & Permissions
- Roles: unchanged.
- Sensitive data: PO dates are Confidential like other PO data; not logged.

### 3.8 Configuration & Feature Flags
None. *Today* is always the real day of the company's time zone (Q1: no override setting).

Fixtures (Q1: fixtures instead of a setting):
- `po_date` on every PO of `backend/fixtures/*/erp/erp.json`, before the invoice dates.
- The non-trade PO samples that must not be delayed (DS-02, DS-11, DS-16, DS-18, DS-26, DS-27) get an invoice date of
  **2027-08-02**: not delayed today (an invoice in the future is not checked, Q2) and not delayed on the demo day
  (2027-08-30, limit 2027-05-30). Their PDFs and the manifest are regenerated.
- DS-28 (delayed invoice) is dated **2026-01-15**: delayed today and on the demo day.
- DS-27 (late PO) has a PO dated after its invoice date.
- A fixture check (unit test) fails when a non-trade sample other than DS-28 would be delayed on the demo day, so the dates
  are refreshed before they age (after 2027-11-02 they would; recorded as technical debt in arc42 §11).
- DS-16 (rejection at approval) moves to a non-trade PO: a trade PO invoice no longer waits for approval.
- New scenarios: DS-26 non-trade PO invoice above the threshold (Pending approval → approved → Posted), DS-27 late PO
  (EX14, accepted → Posted), DS-28 delayed invoice (EX15). DS-03 (trade PO above the threshold) now ends in Posted
  without approval.

### 3.9 Observability
- Log `po_date_missing` (EC-06); the counts of EX14 and EX15 are in `matching_completed` with the other codes.

## 4. Rollout & Rollback
1. Code, fixtures and the contract are released together; no migration.
2. Invoices already in Pending approval stay there (EC-09).

**Rollback:** the previous version cannot read EX14 or EX15; reject or accept them before a rollback.

## 5. Test Scenarios
| ID | Scenario | Level | Covers |
|---|---|---|---|
| TS-01 | `decide` by type: trade above the threshold → Posting; non-trade and non-PO above → Pending approval; no total | Unit | BR-01 |
| TS-02 | Late PO: earlier, same day, later; two POs; no PO date | Unit | BR-02, EC-01, EC-02, EC-06 |
| TS-03 | Delayed invoice: the examples of DEC-073, month ends, no invoice date, trade and non-PO not checked | Unit | BR-03, EC-03, EC-04 |
| TS-04 | Fingerprints of EX14 and EX15 with the invoice date; accepted EX15 stays accepted on a later day | Unit | BR-05, EC-07 |
| TS-05 | Worker with PostgreSQL: today in the company's time zone around midnight | Integration | EC-05 |
| TS-06 | Accept EX14 and EX15 as is → re-run → Posting or Pending approval | Integration | BR-05, EC-10 |
| TS-07 | Fixtures: `po_date` required; DS-01 … DS-25 keep their results except DS-03 (Posted) and DS-16 (non-trade); no non-trade sample except DS-28 is delayed on the demo day | Unit / Integration | BR-06, §3.8 |
| TS-08 | Web App: labels, accept as is allowed for EX14 and EX15, settings label | Unit (Vitest) | BR-07 |
| TS-09 | CI smoke: DS-03 → Posted without approval; DS-26 approval → Posted; DS-27 EX14 accepted → Posted; DS-28 EX15 | E2E | BR-01 – BR-05 |

## 6. Decisions
| Decision | Rationale | ADR |
|---|---|---|
| EX15 is one header-level exception, EX14 one per late line | The invoice date belongs to the invoice; the PO date to each PO line | — |
| No status migration for trade PO invoices already in Pending approval | They were routed by the rule in force; the manager decides them as before | — |
| The demo scenario IDs continue at DS-26 on main | IDs come from the test strategy on main; the unmerged SAPS-47 draft will be renumbered when it resumes | — |

## 7. Open Questions
| # | Question | Proposal | Asked to | Due | Status |
|---|---|---|---|---|---|
| Q1 | Fixture invoices are dated in 2026-12; on the demo day (2027-08-30) every non-trade fixture would be "delayed". How do CI and the demo keep their results? | An optional setting `BUSINESS_DATE` used only by the delayed invoice check | Solution Architect (our company) | — | answered: no setting; create or update fixtures instead (§3.8) |
| Q2 | Should an invoice dated in the future (after today) be checked? | No, not asked; it can be added later | Product Owner (Customer) | — | answered: no ([MTG-20270301-13](../01-requirements/meetings/2027-03-01-non-trade-po-checks-details.md)) |

## 8. Documentation Checklist
- [ ] API spec updated (`api/*.yaml`, 0.11.0)
- [ ] Data model: InvoiceException codes, §4.2 PurchaseOrder `po_date`
- [ ] Glossary: Late PO, Delayed invoice, EX14, EX15
- [ ] SAPS-19, SAPS-20, SAPS-22, SAPS-28, SAPS-49 notes
- [ ] Test strategy: DS-03, DS-16 changed; DS-26 … DS-28
- [ ] Developer Guide: how to see EX14 and EX15; refresh the fixture dates before a later demo
- [ ] arc42 §11: technical debt for fixture dates that age
