---
id: MTG-20270301-15
title: "MTG-20270301-15 — Approval routes with several levels per company"
status: draft            # draft | in-review | approved
owner: "Solution Architect (our company)"
reviewers: ["Solution Architect (our company)"]
last_updated: 2027-03-01
related: [SAPS-55, SCP-IN-24, DEC-077, DEC-078, DEC-079, SCP-IN-06, SCP-IN-13, DEC-009, DEC-014, DEC-015, DEC-021, DEC-038, DEC-054, DEC-056, DEC-071, DEC-075, SAPS-22]
---

# MTG-20270301-15 — Approval routes with several levels per company

> **Assumption:** this meeting took place on the same day as the Phase 2 kickoff (2027-03-01). To be confirmed by the
> Solution Architect (our company).

## 1. Meeting Info
| Field | Value |
|---|---|
| Date | 2027-03-01 |
| Time | TBD |
| Type | requirements workshop |
| Channel | TBD |
| Facilitator | Solution Architect (our company) |
| Note taker | Solution Architect (our company) |
| Recording / slides | none |

## 2. Attendees
| Name | Organization | Role | Present |
|---|---|---|---|
| TBD | Customer | Product Owner | Yes |
| TBD | Our company | Solution Architect | Yes |

## 3. Follow-up from Previous Meetings
| From | Item | Update / new status |
|---|---|---|
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q4 | Kickoff Q8 – Q12: NFR targets, peaks, retention, load test, UI language | Still open |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q1 | Go-live date and budget | Still open |
| [MTG-20270301-3](2027-03-01-tenancy-and-identity.md) #Q1 | Data residency per country | Still open |
| [MTG-20270301-9](2027-03-01-po-invoice-posting-and-matching.md) #A4 | Demo scenario catalog (SAPS-47) | On hold |
| [MTG-20270301-14](2027-03-01-non-po-review.md) #A3 | Feature spec for SAPS-50 | Done: spec approved and implemented |

## 4. Agenda
1. Approval routes with several approval levels per company

## 5. Discussion
- The Product Owner asked for an **approval route per company** with **several approval levels**.
- The Accounting Manager sets the route of their own company on **one screen**.
- How approval works today:
  - one approval threshold per company, in the Matching settings ([DEC-015](../decision-log.md#dec-015), [SCP-IN-13](../scope.md));
  - an invoice needs approval only in these cases:
    - a non-trade PO invoice above the threshold;
    - a non-PO invoice above the threshold or more than 3 months old ([DEC-071](../decision-log.md#dec-071), [DEC-075](../decision-log.md#dec-075));
  - there is one decision: any Accounting Manager of the company decides, and the first decision is final ([DEC-038](../decision-log.md#dec-038));
  - all Accounting Managers are notified ([DEC-021](../decision-log.md#dec-021));
  - [SAPS-22](../../03-features/SAPS-22-invoice-approval.md) §2.3 lists "several approval levels" as out of scope.
- The Solution Architect noted what a route must define. These points are open (§9):
  - when an invoice enters the route;
  - which levels apply to the invoice;
  - who decides at each level;
  - the order of the levels;
  - what happens when the route changes while invoices are waiting.
- Clarifications of the Product Owner:
  - The Accounting Manager sets **how many levels** the route has: at most **5**.
  - The Accounting Manager **names the approvers of each level**. Approvers may be Accounting Members or Accounting
    Managers. The Accounting Manager may name themselves for the last level.
  - Example, for non-trade PO invoices above 300 USD: manager1 sets 3 levels:
    - level 1: member1 and member2;
    - level 2: member3;
    - last level: manager1.
- The Solution Architect noted:
  - Approvers can now be Accounting Members. Today only Accounting Managers can decide an approval
    ([SAPS-22](../../03-features/SAPS-22-invoice-approval.md)).
  - The example sets the route for one case ("non-trade PO above 300 USD"). The levels are therefore not amount bands:
    every level of the route applies. It is open whether each case has its own route (Q1, Q13).
- Users and roles are managed in Keycloak ([DEC-054](../decision-log.md#dec-054)). SAPS knows a user from the seed or after
  their first sign-in. A manager who never signed in may therefore be missing from the list of approvers (Q4).

## 6. Decisions
Proposed by the Solution Architect and confirmed by the Product Owner (Q1 – Q17); logged in the decision log.

| # | Decision | Decided by | Logged as |
|---|---|---|---|
| D1 | `[CR]` New scope item SCP-IN-24: each company has two approval routes, **Non-trade PO** and **Non-PO**, each with 1 – 5 approval levels. The Accounting Manager sets them on one screen ("Approval route"): the levels and the approvers of each level (Accounting Members or Accounting Managers, themselves included). Every level applies to every invoice of the route. The approval threshold stays one company setting. | Product Owner (Customer) | [DEC-077](../decision-log.md#dec-077) |
| D2 | How an invoice goes through its route: levels in order; one approver of the level decides, the first decision is final; a rejection at any level is final; nobody decides two levels of the same invoice; only the approvers of the current level are notified and see it in the Approval queue; any Accounting Manager may decide at any level as a fallback. Refines DEC-009, DEC-021, DEC-038. | Product Owner (Customer) | [DEC-078](../decision-log.md#dec-078) |
| D3 | Route changes and defaults: an invoice keeps the route it entered approval with (snapshot); a company without a route has one level decided by any Accounting Manager; only the last change of a route is kept; approvers are chosen from the users SAPS knows. | Product Owner (Customer) | [DEC-079](../decision-log.md#dec-079) |

## 7. Requirements Captured
| # | Information / requirement | Type | Proposed target | Status |
|---|---|---|---|---|
| R1 | Approval route per company with several approval levels | Scope | DEC-077 `[CR]`; SCP-IN-24; SAPS-55 | logged |
| R2 | The Accounting Manager sets the approval route of their own company on one screen | Functional | DEC-077; SCP-IN-24; SAPS-55 | logged |
| R4 | The Accounting Manager sets the number of levels: at most 5 | Functional | DEC-077; SAPS-55 | logged |
| R5 | The Accounting Manager names the approvers of each level: Accounting Members or Accounting Managers, themselves included (example: member1 and member2, then member3, then manager1) | Functional | DEC-077; SAPS-55 | logged |
| R3 | Rules of the route: cases, order, notifications, changes | Functional | DEC-078, DEC-079; SAPS-55 | logged |

### 7.1 Conflicts with existing items
| Existing item | Conflict | Proposed resolution |
|---|---|---|
| [DEC-009](../decision-log.md#dec-009), [SCP-IN-06](../scope.md) | One approval by an Accounting Manager | `[CR]` approval by the levels of the company's route (DEC-077) |
| [DEC-015](../decision-log.md#dec-015), [SCP-IN-13](../scope.md) | One approval threshold in the Matching settings | None: the threshold stays one company setting (Q13) |
| [SAPS-22](../../03-features/SAPS-22-invoice-approval.md) | Only Accounting Managers can approve or reject at approval | Accounting Members named in the route may decide at their level; the role check becomes "approver of the current level" (DEC-078) |
| [DEC-038](../decision-log.md#dec-038) | Any Accounting Manager decides; the first decision is final | Applies per level, among the approvers of that level (DEC-078) |
| [DEC-021](../decision-log.md#dec-021) | Approval notifications go to all Accounting Managers | They go to the approvers of the current level (DEC-078) |
| [DEC-075](../decision-log.md#dec-075) | A delayed non-PO invoice needs approval even below the threshold | It goes through all levels of the Non-PO route (Q6) |
| [SAPS-22](../../03-features/SAPS-22-invoice-approval.md) §2.3 | Several approval levels are out of scope | Moves into scope with SAPS-55 |
| [SCP-OUT-15](../scope.md) | Four-eyes rule after the PoC | Partly: nobody decides two levels of the same invoice (Q7); deciding an invoice one handled before stays allowed (Q15) |

### 7.2 ADR needs
None expected. The route is business configuration per company, like the processing calendar (DEC-062). The Solution
Architect reviews this again once the open questions are answered.

## 8. Action Items
| # | Action | Owner | Due | Status |
|---|---|---|---|---|
| A1 | Confirm or correct D1 – D3 and answer Q1 – Q17 | Product Owner (Customer) | 2027-03-01 | done |
| A2 | Apply the decisions to the decision log and scope once confirmed | Solution Architect (our company) | 2027-03-01 | done |
| A3 | Create the Linear issue SAPS-55 "Approval routes with several levels" | Solution Architect (our company) | 2027-03-01 | open |
| A4 | Feature spec for SAPS-55 | Solution Architect (our company) | after A3 | open |

## 9. Open Questions
| # | Question | Proposal (Solution Architect) | Owner | Due | Status |
|---|---|---|---|---|---|
| Q1 | Which invoices go through the route? | The same invoices as today: non-trade PO and non-PO invoices that need approval (DEC-071, DEC-075). Trade PO invoices are never approved. Routes per invoice type: see Q13. | Product Owner (Customer) | — | answered: yes |
| Q2 | What decides which levels an invoice needs? | Every level of the route applies to every invoice in the route (no amount bands), as in the example of the Product Owner | Product Owner (Customer) | — | answered: yes |
| Q3 | Who decides at a level? | — | Product Owner (Customer) | — | answered: the people the Accounting Manager names for the level, Accounting Members or Accounting Managers (R5); see Q14 |
| Q4 | Approvers are chosen from the users SAPS knows (seeded, or signed in at least once). Is that acceptable? | Yes. Users and roles stay in Keycloak (DEC-054); the screen lists the company's Accounting Members and Accounting Managers known to SAPS. | Product Owner (Customer) | — | answered: yes |
| Q5 | Are the levels sequential? | Yes: level 1, then level 2, and so on. A rejection at any level is final (DEC-014). The invoice is posted after the last required level approves. | Product Owner (Customer) | — | answered: yes |
| Q6 | Which levels does a non-PO invoice need when it is more than 3 months old but at or below the threshold (DEC-075)? | All levels of the Non-PO route, as for an invoice above the threshold (Q2, Q13) | Product Owner (Customer) | — | answered: yes |
| Q7 | May one person decide two levels of the same invoice? | No. A person who approved one level cannot decide a later level of the same invoice. | Product Owner (Customer) | — | answered: yes |
| Q8 | Who is notified, and who sees the invoice in the Approval queue? | The approvers of the current level. Other Accounting Managers still see the invoice in the invoice list (DEC-057). | Product Owner (Customer) | — | answered: yes |
| Q9 | What is the maximum number of levels? | — | Product Owner (Customer) | — | answered: 5; set by the Accounting Manager (R4) |
| Q10 | The route changes while invoices are waiting for approval. Which route do they follow? | Option 1, snapshot: an invoice keeps the route it entered approval with; the change applies to invoices that enter approval later. On save the screen shows how many waiting invoices keep the previous route; the invoice page shows the route it follows. Options 2 (new route for the remaining levels) and 3 (start again at level 1) were discussed and not chosen. | Product Owner (Customer) | — | answered: option 1 |
| Q11 | What is the route of a company that has not set one? | One level decided by any Accounting Manager of the company. This is today's behavior, so existing data keeps working. | Product Owner (Customer) | — | answered: yes |
| Q12 | Should the invoice show its approval history (level, approver, decision, time) and the Approval route screen show who changed the route last? | Yes for both. Only the last change of the route is kept, as for the Matching settings (DEC-046). | Product Owner (Customer) | — | answered: yes |
| Q13 | The example names one case: "non-trade PO above 300 USD". Is there one route per case: (a) non-trade PO invoice above the threshold, (b) non-PO invoice above the threshold, (c) non-PO invoice more than 3 months old? Or one route for all? And does the threshold stay one company setting? | One route per invoice type that needs approval: **Non-trade PO** and **Non-PO**. A non-PO invoice that is above the threshold, more than 3 months old, or both goes through the Non-PO route once. The threshold stays one company setting; the Approval route screen shows it and links to the Matching settings. | Product Owner (Customer) | — | answered: yes |
| Q14 | A level has several approvers (member1 and member2). Does one of them decide for the level, or must all of them approve? | One of them decides for the level; the first decision is final (DEC-038 per level) | Product Owner (Customer) | — | answered: yes |
| Q15 | May an approver decide an invoice they handled before, for example the member who claimed it, corrected it or confirmed its review (SCP-OUT-15)? | Yes, allowed; Q7 only stops one person from deciding two levels | Product Owner (Customer) | — | answered: yes |
| Q16 | Must the last level be an Accounting Manager? | No rule: any level may hold Accounting Members, Accounting Managers or both; the example is one possible setup | Product Owner (Customer) | — | answered: yes |
| Q17 | An approver can no longer sign in (left the company, role removed in Keycloak), so a level has no active approver. What happens to waiting invoices? | Any Accounting Manager of the company may always decide at any level as a fallback; the Approval route screen warns about approvers without access | Product Owner (Customer) | — | answered: yes |
| Q18 | Priority of SCP-IN-24 (Must / Should / Could), and is it part of the Phase 2 demo on 2027-08-30 ([DEC-052](../decision-log.md#dec-052))? | — | Product Owner (Customer) | TBD | open |

## 10. Next Meeting
- On demand.

## 11. Customer Confirmation
| Field | Value |
|---|---|
| Summary sent on | not sent; the Product Owner reviews the minutes directly |
| Confirmed on | pending |
| Reference | this document |
| Corrections received | none |
