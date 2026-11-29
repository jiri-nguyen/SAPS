---
id: MTG-20270301-12
title: "MTG-20270301-12 — Approval by invoice type and checks of non-trade PO invoices"
status: draft            # draft | in-review | approved
owner: "Solution Architect (our company)"
reviewers: ["Solution Architect (our company)"]
last_updated: 2027-03-01
related: [DEC-009, DEC-013, DEC-015, DEC-033, DEC-035, DEC-063, DEC-067, DEC-068, SAPS-22, SAPS-28, SAPS-47, SAPS-49]
---

# MTG-20270301-12 — Approval by invoice type and checks of non-trade PO invoices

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
| [SAPS-47](https://linear.app/jiringuyen/issue/SAPS-47) spec Q1 – Q7 | Phase 2 demo scenarios and acceptance | Put on hold by the Product Owner; the draft spec stays on its branch, not merged |
| [MTG-20270301-9](2027-03-01-po-invoice-posting-and-matching.md) #A4 | Demo scenario catalog for the new flows (SAPS-47) | On hold with SAPS-47 |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q4 | Kickoff Q8 – Q12: NFR targets, peaks, retention, load test, UI language; priority of SAPS-50 | Still open |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q1 | Go-live date and budget | Still open |
| [MTG-20270301-3](2027-03-01-tenancy-and-identity.md) #Q1 | Data residency per country | Still open |

## 4. Agenda
1. Approval above 300 USD per invoice type
2. Checks of non-trade PO invoices: late PO, delayed invoice
3. Posting of non-trade PO invoices

## 5. Discussion
- Trade PO invoices: the check "above 300 USD needs review" is removed.
- The check "above 300 USD needs review" applies to non-trade PO invoices.
- Non-trade PO invoices:
  - above 300 USD → review;
  - **late PO**: the PO date is later than the invoice date → review;
  - **delayed invoice**: the invoice date is more than 3 months before the current date → review;
  - no problem → posted automatically, like a trade PO invoice.
- The Product Owner accepted the Solution Architect's proposals Q1 – Q8: the check is the invoice total against the approval
  threshold, "review" above it is the Accounting Manager's approval, non-PO invoices keep the approval, late PO and delayed
  invoice are exceptions EX14 and EX15 that may be accepted as is, for non-trade PO invoices only, 3 calendar months in the
  company's time zone, a PO of the same day is fine, each line against its own PO, no invoice date → EX15.

## 6. Decisions
Proposed by the Solution Architect and confirmed by the Product Owner (Q1 – Q8); logged in the decision log.

| # | Decision | Decided by | Logged as |
|---|---|---|---|
| D1 | `[CR]` The approval above the approval threshold (default 300 USD) applies to non-trade PO invoices only; trade PO invoices are posted without it (the invoice total against the approval threshold, approved by the Accounting Manager; non-PO invoices keep the approval). Partly supersedes DEC-009 and DEC-013; changes SCP-IN-06 | Product Owner (Customer) | [DEC-071](../decision-log.md#dec-071) |
| D2 | Late PO check for non-trade PO invoices: the PO date is later than the invoice date → new exception EX14 "Late PO"; the PO date comes from the ERP (dummy ERP data, DEC-067) | Product Owner (Customer) | [DEC-072](../decision-log.md#dec-072) |
| D3 | Delayed invoice check for non-trade PO invoices: the invoice date is more than 3 months before today (company time zone) → new exception EX15 "Delayed invoice" | Product Owner (Customer) | [DEC-073](../decision-log.md#dec-073) |

A non-trade PO invoice without any of these problems is posted automatically; this is already the rule of
[DEC-063](../decision-log.md#dec-063) — no new decision.

## 7. Requirements Captured
| # | Information / requirement | Type | Proposed target | Status |
|---|---|---|---|---|
| R1 | Trade PO invoices: no review above 300 USD | Functional | DEC-071 `[CR]`; SCP-IN-06; SAPS-22 | logged |
| R2 | Non-trade PO invoices: above 300 USD → review | Functional | DEC-071; SCP-IN-06 | logged |
| R3 | Non-trade PO invoices: PO date later than the invoice date (late PO) → review | Functional | DEC-072; new issue SAPS-54 | logged |
| R4 | Non-trade PO invoices: invoice date more than 3 months before today (delayed invoice) → review | Functional | DEC-073; SAPS-54 | logged |
| R5 | Non-trade PO invoices without problems are posted automatically | Functional | DEC-063 (unchanged) | confirmed |
| R6 | SAPS-47 on hold | Priority | backlog | logged |

### 7.1 Conflicts with existing items
| Existing item | Conflict | Proposed resolution |
|---|---|---|
| [DEC-009](../decision-log.md#dec-009), [DEC-013](../decision-log.md#dec-013), [SCP-IN-06](../scope.md) | Approval above the threshold applies to every invoice type, non-PO included | DEC-071: non-trade PO only (non-PO per Q3) |
| [DEC-063](../decision-log.md#dec-063), [SAPS-49](../../03-features/SAPS-49-straight-through-posting.md) BR-01 | "Above the threshold: posted after the Accounting Manager approves" for every type | DEC-071 refines it per invoice type |
| [DEC-015](../decision-log.md#dec-015), [SCP-IN-13](../scope.md) | The approval threshold setting applies to all invoices | Unchanged setting; it applies to the types of DEC-071 (Q6) |
| [DEC-033](../decision-log.md#dec-033), [DEC-068](../decision-log.md#dec-068) | Exception list EX1 – EX13; changes need a new decision | DEC-072, DEC-073 add EX14, EX15 |
| [DEC-035](../decision-log.md#dec-035) | List of exceptions that may be accepted as is | Q4 |
| [DEC-067](../decision-log.md#dec-067) | The dummy ERP data has no PO date | DEC-072 adds it |

### 7.2 ADR needs
None (rules inside the existing matching; the PO date comes through the ERP Data Port).

## 8. Action Items
| # | Action | Owner | Due | Status |
|---|---|---|---|---|
| A1 | Confirm or correct D1 – D3 and answer Q1 – Q8 | Product Owner (Customer) | 2027-03-01 | done |
| A2 | Apply the decisions to the decision log and scope once confirmed | Solution Architect (our company) | 2027-03-01 | done |
| A3 | Feature spec for SAPS-54 | Solution Architect (our company) | after A1 | open |

## 9. Open Questions
| # | Question | Proposal (Solution Architect) | Owner | Due | Status |
|---|---|---|---|---|---|
| Q1 | "PO > 300 USD": is it the invoice total (tax included), as the approval threshold today (DEC-009), or the PO amount? | The invoice total, tax included, against the approval threshold setting (default 300 USD) | Product Owner (Customer) | — | answered: yes |
| Q2 | "Review" above 300 USD: is it the approval by the Accounting Manager as today? | Yes: Pending approval, Accounting Manager approves or rejects, then posting | Product Owner (Customer) | — | answered: yes |
| Q3 | Non-PO invoices: does the approval above 300 USD still apply after the manual review (EX2)? | Yes, unchanged (DEC-013); SAPS-50 may change the non-PO flow later | Product Owner (Customer) | — | answered: yes |
| Q4 | "Review" for a late PO or a delayed invoice: an exception for the Accounting Member, who may accept it as is or reject the invoice? | Yes: EX14 and EX15 go to the exception queue and may be accepted as is (added to DEC-035); after acceptance the workflow runs again and the invoice is posted (or approved first) | Product Owner (Customer) | — | answered: yes |
| Q5 | Late PO and delayed invoice also for trade PO invoices? | No, non-trade PO only, as stated | Product Owner (Customer) | — | answered: yes |
| Q6 | Delayed invoice: what is "more than 3 months"? Should the 3 months be a setting like the tolerance? | Calendar months in the company's time zone: delayed when the invoice date is before today minus 3 months (an invoice of 2027-03-31 checked on 2027-06-30 is not delayed, on 2027-07-01 it is). Fixed at 3 months; a setting only if the Product Owner wants to change it | Product Owner (Customer) | — | answered: yes |
| Q7 | Late PO: is a PO dated the same day as the invoice fine? Which PO date for an invoice with several non-trade POs? | Same day is fine; each line is checked against the date of its own PO | Product Owner (Customer) | — | answered: yes |
| Q8 | A non-trade PO invoice without an invoice date: which exception? | EX15 with the message "no invoice date"; the member enters the date (the date is a matching field, DEC-069) | Product Owner (Customer) | — | answered: yes |

## 10. Next Meeting
- On demand.

## 11. Customer Confirmation
| Field | Value |
|---|---|
| Summary sent on | not sent; the Product Owner reviews the minutes directly |
| Confirmed on | pending |
| Reference | this document |
| Corrections received | none |
