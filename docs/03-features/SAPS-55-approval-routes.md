---
id: "SAPS-55"
title: "SAPS-55 — Approval routes with several levels"
status: approved         # draft | in-review | approved | deprecated
owner: "Claude Code (developer)"
reviewers: ["Solution Architect / Tech Lead (our company)"]
last_updated: 2027-03-01
related: [MTG-20270301-15, SCP-IN-24, SCP-IN-06, SCP-IN-08, DEC-009, DEC-014, DEC-015, DEC-021, DEC-038, DEC-046, DEC-054, DEC-057, DEC-071, DEC-075, DEC-077, DEC-078, DEC-079, NFR-SEC-001, SAPS-22, SAPS-24, SAPS-28, SAPS-50, SAPS-54]
---

# SAPS-55 — Approval routes with several levels

## 1. Summary
Each company gets two **approval routes**, **Non-trade PO** and **Non-PO**, with 1 – 5 **approval levels** each
([DEC-077](../01-requirements/decision-log.md#dec-077)). On one screen the Accounting Manager names the approvers of every
level. Approvers can be Accounting Members or Accounting Managers, the Accounting Manager themselves included.

An invoice that needs approval goes through all levels of its route in order. At each level:
- one named approver decides;
- a rejection at any level is final;
- nobody decides two levels of the same invoice;
- any Accounting Manager may decide as a fallback ([DEC-078](../01-requirements/decision-log.md#dec-078)).

An invoice keeps the route it entered approval with. A company without a route keeps today's behavior
([DEC-079](../01-requirements/decision-log.md#dec-079)).

| Item | Value |
|---|---|
| Linear | [SAPS-55](https://linear.app/jiringuyen/issue/SAPS-55) |
| Use cases | UC-04 Approve invoice; new UC-11 Set approval route ([§1](../02-architecture/arc42/01-introduction-and-goals.md#use-cases)) |
| Scope items | [SCP-IN-24](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-06](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-08](../01-requirements/scope.md#31-functional-capabilities) |
| Target release | TBD ([MTG-20270301-15](../01-requirements/meetings/2027-03-01-approval-routes.md) Q18) |

## 2. Requirements

### 2.1 Business Rules
| ID | Rule | Source |
|---|---|---|
| BR-01 | **Routes.** A company has at most one route per invoice type: `NON_TRADE_PO` and `NON_PO`. Trade PO invoices are never approved (DEC-071), so there is no route for them. | DEC-077 |
| BR-02 | **Levels and approvers.** A route has 1 – 5 levels, numbered from 1. Each level has at least one approver. An approver is an active Accounting Member or Accounting Manager of the company that SAPS knows (seeded, or signed in at least once). A person appears at most once per route: they could never decide a second level (BR-07). | DEC-077, DEC-078 |
| BR-03 | **Route screen.** Only the Accounting Manager opens "Approval routes" and saves a route. It shows both routes, the approval threshold (read-only, with a link to Matching settings) and the last change (who, when). Only the last change is kept. A save replaces the whole route of one invoice type. | DEC-077, DEC-079, DEC-046 |
| BR-04 | **Entering approval.** Which invoices need approval does not change (SAPS-54, SAPS-50 BR-05). When an invoice goes to Pending approval, SAPS copies the route of its type (snapshot): approvers and their names. The invoice starts at level 1. Without a route for the type, the snapshot is the **default route**: one level, any Accounting Manager of the company. | DEC-077, DEC-079 |
| BR-05 | **Snapshot.** Changing a route does not change invoices already in Pending approval. The save answers with the number of invoices of that type still waiting; the screen shows "N invoices waiting for approval keep their previous route." | DEC-079 |
| BR-06 | **Decision at a level.** Who may decide at the current level: a named approver of that level, or any Accounting Manager of the company (fallback). The first decision for the level is final. An approval at a level below the last moves the invoice to the next level; it stays in Pending approval. An approval at the last level → Posting and `post_invoice` (SAPS-49). A rejection at any level → Rejected, with a comment (DEC-014). | DEC-078, DEC-038 |
| BR-07 | **One level per person.** Someone who decided a level of an invoice cannot decide another level of it, also not as a fallback (`403`). Deciding an invoice one handled before (claim, correction, review) is allowed. | DEC-078 |
| BR-08 | **Notifications and queue.** When an invoice enters a level, the approvers of that level get `APPROVAL_REQUESTED`. On the default route, all Accounting Managers get it, as today. The Approval queue shows the invoices waiting at a level where the caller is a named approver, plus, for Accounting Managers, the invoices on the default route. Accounting Members get the menu item "Approval queue". Everyone still finds every invoice in "All invoices" (DEC-057). | DEC-078, DEC-021 |
| BR-09 | **No eligible approver.** No named approver of a level is active any more, so nobody can be notified. The Accounting Managers are notified instead. The route screen marks approvers that are no longer active ("no access"). | DEC-078 |
| BR-10 | **History.** The invoice page shows the route the invoice follows: each level with its approvers and its decision (who, when, comment, "as fallback"), and the current level. The approval reasons stay as in SAPS-50 BR-06. | DEC-078, DEC-079 |

### 2.2 Affected NFRs
| NFR | How this feature is affected |
|---|---|
| [NFR-SEC-001](../01-requirements/nfr.md#nfr-sec-001) | The approval check is no longer "role is Accounting Manager". It is "named approver of the current level, or Accounting Manager, and not a decider of another level". The SAPS API checks it, not the Web App. |

### 2.3 Out of Scope
- Amount bands per level, routes per vendor, cost center or GL account (DEC-077: every level applies).
- Parallel levels; "all approvers of a level must approve".
- Delegation, out-of-office substitutes, approval by e-mail.
- A history of route changes (only the last change, DEC-079); deleting a route to go back to the default.
- Returning an invoice to an earlier level or to Exception (SCP-OUT-14).

## 3. Design

### 3.1 Affected Building Blocks
| Container | Change | Description |
|---|---|---|
| SAPS API | modified | Routes read and saved; company users listed; the approval decision per level with the new permission check; the snapshot when an invoice enters Pending approval (non-PO review confirmation); the `approver=me` filter |
| SAPS Worker | modified | Matching takes the snapshot when a non-trade PO invoice goes to Pending approval and notifies the approvers of level 1 |
| SAPS Web App | modified | New screen "Approval routes" (Accounting Manager); Approval queue for both roles; the invoice page shows the route, the levels and the decision buttons for whoever may decide |
| SAPS Database | modified | `approval_route`, `approval_route_approver`; `invoice.approval_route`, `invoice.approval_level`; `approval.level`, `approval.as_fallback` (migration 0015) |
| Keycloak, fixtures | modified | Every demo company gets 5 Accounting Members and 2 Accounting Managers (Q1) |

### 3.2 Main Flow
```mermaid
sequenceDiagram
    autonumber
    actor Manager as Accounting Manager
    actor Approver as Approver of a level
    participant FE as SAPS Web App
    participant API as SAPS API
    participant DB as SAPS Database
    participant Broker as SAPS Message Broker

    Manager->>FE: Approval routes, set levels and approvers, Save
    FE->>API: PUT /v1/approval-routes/NON_TRADE_PO [HTTPS]
    API->>DB: Replace the route, count waiting invoices [SQL]
    API-->>FE: 200, the route and the waiting count
    Note over API,DB: Later, an invoice of the type enters Pending approval: snapshot of the route, level 1, approvers of level 1 notified
    Approver->>FE: Approval queue, open the invoice, Approve
    FE->>API: POST /v1/invoices/{id}/approval with the level [HTTPS]
    API->>DB: Lock, check level and approver, insert the decision [SQL]
    alt Rejected
        API->>DB: Rejected [SQL]
    else Approved below the last level
        API->>DB: Next level, notify its approvers [SQL]
    else Approved at the last level
        API->>DB: Posting [SQL]
        API->>Broker: post_invoice [Redis]
    end
    API-->>FE: 200, the invoice
```

### 3.3 Edge Cases & Error Handling
| ID | Case | Expected behavior | Response / signal |
|---|---|---|---|
| EC-01 | Two approvers of a level decide at the same time | The first wins. The second request names a level that is no longer current, or the invoice is no longer Pending approval. | `409` |
| EC-02 | The caller is not a named approver of the current level and not an Accounting Manager | Refused | `403` |
| EC-03 | The caller decided an earlier level of the invoice (also as a fallback) | Refused (BR-07) | `403` |
| EC-04 | Route with 0 or more than 5 levels, a level without approvers, an unknown, inactive or other-company user, a person twice | Refused, nothing saved; `errors` name the field (`levels[1].approverIds`) | `422` |
| EC-05 | Route for `TRADE_PO` | Refused | `404` |
| EC-06 | The route changes while invoices wait | Waiting invoices keep their snapshot (BR-05) | waiting count in the response |
| EC-07 | A named approver loses access after the snapshot | Others of the level or a fallback manager decide; the route screen marks the user (BR-09) | — |
| EC-08 | Nobody named on the level is active when the invoice enters it | The Accounting Managers are notified | Log `approval_level_no_approver` |
| EC-09 | Every person still able to decide has already decided another level | The invoice waits; an Accounting Manager who has not decided yet can still decide; no exception to BR-07, not even for a rejection (Q2) | Log `approval_level_no_approver` |
| EC-10 | Invoices already in Pending approval when the feature is released | They follow the default route: level 1, any Accounting Manager | migration |
| EC-11 | Sending `post_invoice` fails after the last level | Stays in Posting; the sweeper re-sends (SAPS-49 BR-12) | Log `posting_not_sent` |

### 3.4 API Changes
Contract version 0.12.0 → **0.13.0** ([saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml)). No breaking change:
the Web App is the only client and is released with the API.

| operationId | Method & path | Change | Breaking | Spec |
|---|---|---|---|---|
| getApprovalRoutes | GET /v1/approval-routes | **New**, Accounting Manager. The approval threshold and both routes: `invoiceType`, `levels[]` (`level`, `approvers[]`: `id`, `displayName`, `role`, `active`), `updatedBy`, `updatedAt`. A missing route is `null` (default route). | No | saps-api.openapi.yaml |
| updateApprovalRoute | PUT /v1/approval-routes/{invoiceType} | **New**, Accounting Manager. Body `{levels: [{approverIds: [uuid]}]}`; `200` with the route and `waitingInvoices`; `422` field errors; `404` for `TRADE_PO` | No | saps-api.openapi.yaml |
| listCompanyUsers | GET /v1/users | **New**, Accounting Manager. Active users of the caller's company: `id`, `displayName`, `role` (the approver picker) | No | saps-api.openapi.yaml |
| decideInvoiceApproval | POST /v1/invoices/{invoiceId}/approval | Both roles. Body adds `level` (required; `409` when it is not the current level). `403` per BR-07 and EC-02. An approval below the last level answers `200` with `PENDING_APPROVAL` and the next level. | No | saps-api.openapi.yaml |
| listInvoices | GET /v1/invoices | New filter `approver=me` (BR-08) | No | saps-api.openapi.yaml |
| getInvoice | GET /v1/invoices/{invoiceId} | `Invoice.approvalRoute`: `defaultRoute`, `currentLevel`, `levels[]` (`level`, `approvers[]`, `decision`: `Approval` or null); `Approval` adds `level` and `asFallback`; `Invoice.canDecideApproval` for the caller | No | saps-api.openapi.yaml |

### 3.6 Data Model Changes
| Entity | Change | Migration | Backward compatible |
|---|---|---|---|
| ApprovalRoute (new) | `tenant_id`, `invoice_type` (PK together), `updated_by`, `updated_at` | `0015_approval_routes` | Yes |
| ApprovalRouteApprover (new) | `tenant_id`, `invoice_type`, `level_number` (1 – 5), `user_id` → UserAccount; unique (`tenant_id`, `invoice_type`, `user_id`) | same | Yes |
| [Invoice](../02-architecture/data-model.md#invoice) | `approval_route` JSONB null (snapshot: levels with approver IDs and names; null = default route), `approval_level` smallint null (current level while Pending approval) | same | Yes: existing waiting invoices get `approval_level = 1`, default route |
| [Approval](../02-architecture/data-model.md#approval) | `level` smallint not null (existing rows: 1), `as_fallback` boolean not null (default false); unique (`invoice_id`, `level`) | same | Yes |
| [Notification](../02-architecture/data-model.md#notification) | `APPROVAL_REQUESTED` may go to Accounting Members | — | Yes |

The new tables carry `tenant_id` with row-level security, like every tenant-owned table (ADR-0009).

### 3.7 Security & Permissions
- Roles:
  - Accounting Manager: reads and saves routes, lists company users, decides at any level as a fallback.
  - Accounting Member: decides only where they are named.
- Authorization check: in the SAPS API approval service, with the invoice row locked:
  1. tenant (`404`);
  2. status and current level (`409`);
  3. approver or manager, and not a decider of another level (`403`);
  4. comment (`422`).
- Sensitive data: approver names are Restricted (UserAccount `display_name`). They are shown to signed-in users of the same company only and are not logged.
- Audit:
  - `APPROVE` and `REJECT` events add `{level, levelCount, asFallback}`. An intermediate approval is an event from Pending approval to Pending approval.
  - A route save is an `INFO` log `approval_route_updated` with the type, the level count and the user ID. There is no invoice event, because a route is not an invoice.

### 3.8 Configuration & Feature Flags
None. Fixtures (Q1):
- every demo company (`vn`, `sg`, `my`) has `member1` – `member5` (Accounting Members) and `manager1`, `manager2`
  (Accounting Managers) at its e-mail domain, in `companies.json` and in the Keycloak realm import
  (`deploy/keycloak/realm-saps.json`); new users: `member3` – `member5`, `manager2`;
- no route is seeded: the demo starts on the default route, and the manager sets the route in the demo;
- new sample DS-31 (non-trade PO invoice of 440 USD, vendor V002): a second invoice above the threshold, so a route can be set after DS-26 was approved on the default route.

### 3.9 Observability
- Logs:
  - `approval_route_updated`;
  - `approval_level_decided` (invoice ID, level, decision, fallback);
  - `approval_level_no_approver` (EC-08, EC-09).
- Alerts: none.

## 4. Rollout & Rollback
1. Migration 0015:
   - creates the route tables;
   - adds the invoice and approval columns;
   - sets `approval_level = 1` on invoices in Pending approval and `level = 1` on existing approvals.
2. Code and contract are released together. Companies start on the default route.

**Rollback:** the downgrade drops the new tables and columns. Invoices waiting at level 2 or later then have only one
approval left: any Accounting Manager decides as before. Saved routes are lost.

## 5. Test Scenarios
| ID | Scenario | Level | Covers |
|---|---|---|---|
| TS-01 | Route validation: 1 – 5 levels, empty level, duplicate person, inactive, unknown or other-company user, `TRADE_PO` | Unit / Integration | BR-01, BR-02, EC-04, EC-05 |
| TS-02 | Who may decide: named approver, fallback manager, member not named, decider of an earlier level, wrong level | Unit | BR-06, BR-07, EC-01 – EC-03 |
| TS-03 | Snapshot at entry, from matching (non-trade PO) and from the non-PO review; default route without a route; a change after entry does not affect it | Integration | BR-04, BR-05, EC-06 |
| TS-04 | Three levels: approve, approve, approve → Posting and `post_invoice`; reject at level 2 → Rejected; notifications per level | Integration | BR-06, BR-08 |
| TS-05 | `approver=me` for a member and a manager; RLS on the new tables | Integration | BR-08 |
| TS-06 | Migration 0015 on a database with a waiting invoice and an earlier approval | Integration | EC-10 |
| TS-07 | Web App: route editor (add and remove levels, pick approvers, limit 5, errors, waiting count); Approval queue for members; invoice page route and buttons | Unit (Vitest) | BR-03, BR-08, BR-10 |
| TS-08 | CI smoke: the manager sets the Non-trade PO route (member1 or member2, member3, manager1); DS-31 goes through the three levels to Posted. A member not named → `403`. | E2E | all |

## 6. Decisions
| Decision | Rationale | ADR |
|---|---|---|
| Routes in two tables, the snapshot as JSONB on the invoice | The route needs foreign keys to users. The snapshot must not change when users or routes change (DEC-079). | — |
| `level` in the approval request | A stale page cannot approve the next level by mistake (EC-01) | — |
| A person at most once per route (BR-02) | Follows from "nobody decides two levels"; avoids a level that a person could never decide | — |
| The Approval queue is a filter of `listInvoices` (`approver=me`) | Same list, paging and filters as the other queues | — |
| No ADR | Business configuration per company, like the processing calendar; no new container or technology | — |

## 7. Open Questions
| # | Question | Proposal | Asked to | Due | Status |
|---|---|---|---|---|---|
| Q1 | The demo companies have member1, member2 and manager1. The Product Owner's example has member3. Add demo users? | — | Product Owner (Customer) | — | answered: every demo company gets 5 Accounting Members and 2 Accounting Managers (§3.8) |
| Q2 | EC-09: everyone who could decide a level has already decided another level of the invoice. Example: the only Accounting Manager approved level 1 as a fallback and is the only person left for level 2. The invoice can then never be decided. Allow that manager to **reject** (not approve) in this case? | No. The invoice waits; another Accounting Manager can decide; the logs show it. It needs a company with one manager whose named approvers all lost access. | Product Owner (Customer) | — | answered: agreed, no exception |

## 8. Documentation Checklist
- [x] API spec updated (`api/*.yaml`, 0.13.0)
- [x] Data model: ApprovalRoute, ApprovalRouteApprover, Invoice, Approval, Notification, ERD
- [x] Glossary: Approval route, Approval level, Approver, Default route, Fallback approval
- [x] arc42 §1: UC-11 Set approval route; use case diagram
- [x] SAPS-22, SAPS-24 notes
- [x] Test strategy: approval route scenario
- [x] Developer Guide: how to set a route and approve per level
