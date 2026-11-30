---
id: MTG-20270301-14
title: "MTG-20270301-14 — Human review of non-PO invoices (SAPS-50)"
status: draft            # draft | in-review | approved
owner: "Solution Architect (our company)"
reviewers: ["Solution Architect (our company)"]
last_updated: 2027-03-01
related: [SAPS-50, SCP-IN-16, DEC-006, DEC-010, DEC-035, DEC-048, DEC-063, DEC-064, DEC-071, DEC-073]
---

# MTG-20270301-14 — Human review of non-PO invoices (SAPS-50)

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
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q4 | Kickoff Q7: what the "automated checks for non-PO invoices" (SAPS-50) are | Answered: a human review of the extracted data, no automated checks → R1 – R3 |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q4 | Kickoff Q8 – Q12: NFR targets, peaks, retention, load test, UI language | Still open |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q1 | Go-live date and budget | Still open |
| [MTG-20270301-3](2027-03-01-tenancy-and-identity.md) #Q1 | Data residency per country | Still open |
| [MTG-20270301-9](2027-03-01-po-invoice-posting-and-matching.md) #A4 | Demo scenario catalog (SAPS-47) | On hold |

## 4. Agenda
1. The flow of non-PO invoices (SAPS-50, SCP-IN-16)

## 5. Discussion
- A non-PO invoice goes through extraction. Then a person reviews the extracted fields and corrects the wrong ones before
  the invoice is posted to the ERP.
- The Solution Architect noted that the system already does most of this:
  - a non-PO invoice raises EX2 "manual review" ([DEC-006](../decision-log.md#dec-006));
  - an Accounting Member claims it, corrects the data and accepts it;
  - the workflow runs again and the invoice is posted, or approved first when its total is above the approval threshold
    ([DEC-063](../decision-log.md#dec-063), [DEC-071](../decision-log.md#dec-071)).
- What SAPS-50 must still settle: what a posting of a non-PO invoice needs in the ERP, the wording of the review step, and
  whether "automated checks" are still wanted.
- Additions of the Product Owner:
  - A non-PO invoice dated more than 3 months before today also needs a review by the Accounting Manager.
  - The Product Owner asked whether the workflow really runs again after a member confirms a non-PO invoice, and what it
    runs. Today (DEC-063) the re-run repeats the duplicate check, the type derivation, matching and the approval decision,
    never extraction. For a non-PO invoice only the duplicate check and EX2 would be checked again.
  - The Product Owner wants a non-PO invoice to go on at once after the member's review, with no re-run:
    - if a manager review is needed, the invoice waits for the Accounting Manager;
    - after the manager's confirmation, or straight after the member's review when no manager review is needed, it is
      posted to the ERP automatically.
  - The Solution Architect noted that a correction of the vendor or the invoice number during the review already re-runs
    the duplicate check when it is saved (DEC-010, DEC-024), so skipping the re-run at the confirmation loses nothing.

## 6. Decisions
Proposed by the Solution Architect and confirmed by the Product Owner (Q1 – Q9); logged in the decision log.

| # | Decision | Decided by | Logged as |
|---|---|---|---|
| D1 | `[CR]` SCP-IN-16 changes from "automated checks for non-PO invoices" to "human review of non-PO invoices": after extraction an Accounting Member reviews and corrects the extracted fields, enters GL account and cost center per line, then confirms ("Confirm review"). No automated checks. | Product Owner (Customer) | [DEC-074](../decision-log.md#dec-074) |
| D2 | A non-PO invoice needs the Accounting Manager's review (the approval) when its total is above the approval threshold **or** its invoice date is more than 3 months before today (the rule of DEC-073, measured when the member confirms). Refines DEC-071 for non-PO invoices. | Product Owner (Customer) | [DEC-075](../decision-log.md#dec-075) |
| D3 | When the member confirms the review of a non-PO invoice, the workflow does **not** run again: the invoice goes at once to Pending approval (D2) or to Posting. After the manager approves it is posted. Refines DEC-063 for non-PO invoices; PO invoices keep the re-run. | Product Owner (Customer) | [DEC-076](../decision-log.md#dec-076) |

## 7. Requirements Captured
| # | Information / requirement | Type | Proposed target | Status |
|---|---|---|---|---|
| R1 | Non-PO invoices: extraction, then human review of the extracted fields | Functional | DEC-074 `[CR]`; SCP-IN-16; SAPS-50 | logged |
| R2 | The reviewer corrects wrongly extracted fields | Functional | existing: correction during exception handling (SAPS-20) | confirmed |
| R3 | After the review the invoice is posted to the ERP | Functional | existing: DEC-063, DEC-064 | confirmed |
| R4 | Non-PO invoice dated more than 3 months before today → review by the Accounting Manager | Functional | DEC-075; SAPS-50 | logged |
| R5 | No re-run after the member's review of a non-PO invoice: on to the manager or to posting at once | Functional | DEC-076; SAPS-50 | logged |

### 7.1 Conflicts with existing items
| Existing item | Conflict | Proposed resolution |
|---|---|---|
| [SCP-IN-16](../scope.md) "Automated checks for non-PO invoices" | R1 asks for a human review, not automated checks | DEC-074 changes SCP-IN-16 |
| [DEC-006](../decision-log.md#dec-006) | "Non-PO invoices … no automated checks in the PoC" | Confirmed for Phase 2 by DEC-074 |
| [DEC-035](../decision-log.md#dec-035) | EX2 is closed with "Accept as is" | Q4: the button reads "Confirm review" for EX2 |
| [DEC-071](../decision-log.md#dec-071) | Non-PO approval only above the threshold | DEC-075 adds the delayed invoice date |
| [DEC-063](../decision-log.md#dec-063), [SAPS-49](../../03-features/SAPS-49-straight-through-posting.md) BR-04 | Accepting the last exceptions re-runs the workflow, for every type | DEC-076: not for non-PO invoices |
| [DEC-073](../decision-log.md#dec-073) | Delayed invoice is an exception (EX15) for non-trade PO invoices | For non-PO invoices it is a reason for the manager review, not an exception (DEC-075) |

### 7.2 ADR needs
None.

## 8. Action Items
| # | Action | Owner | Due | Status |
|---|---|---|---|---|
| A1 | Confirm or correct D1 – D3 and answer Q1 – Q9 | Product Owner (Customer) | 2027-03-01 | done |
| A2 | Apply the decisions to the decision log and scope once confirmed | Solution Architect (our company) | 2027-03-01 | done |
| A3 | Feature spec for SAPS-50 | Solution Architect (our company) | after A1 | open |

## 9. Open Questions
| # | Question | Proposal (Solution Architect) | Owner | Due | Status |
|---|---|---|---|---|---|
| Q1 | A non-PO invoice has no PO to take the accounting from. Must the reviewer enter an accounting assignment for posting (for example GL account and cost center per line)? | Yes: GL account and cost center per line, required before the review can be confirmed, chosen from a list of the company's valid values (dummy ERP data until SAPS-48) | Product Owner (Customer) | — | answered: yes |
| Q2 | Which fields must the reviewer check? | All extracted header and line fields, plus the assignment of Q1; no field-by-field checklist: confirming the review confirms the whole invoice | Product Owner (Customer) | — | answered: yes |
| Q3 | Approval above the threshold still applies to non-PO invoices after the review (DEC-071)? | Yes; together with the delayed invoice date (D2) | Product Owner (Customer) | — | answered: yes |
| Q4 | The review step is EX2 in the exception queue today, closed with "Accept as is". Keep it there, with the button "Confirm review" for non-PO invoices? | Yes: same queue, claim and correction; the button reads "Confirm review" when EX2 is open | Product Owner (Customer) | — | answered: yes |
| Q5 | Do the duplicate check (EX9) and an unreadable file (EX1) still apply to non-PO invoices? | Yes, unchanged | Product Owner (Customer) | — | answered: yes |
| Q6 | Any other automated check for non-PO invoices? | No; the delayed invoice date only routes the invoice to the manager (D2) | Product Owner (Customer) | — | answered: yes |
| Q7 | A non-PO invoice without an invoice date: can the member confirm the review? | No: the invoice date is required to confirm (it decides D2 and the posting date) | Product Owner (Customer) | — | answered: yes |
| Q8 | Should the Accounting Manager see why the invoice waits (above the threshold, delayed invoice, or both)? | Yes: the approval screen names the reasons | Product Owner (Customer) | — | answered: yes |
| Q9 | After the member confirms, nothing is checked again (D3). If the member changes the vendor or the invoice number, the duplicate check runs when the correction is saved, before the confirmation (DEC-010). Is that enough? | Yes | Product Owner (Customer) | — | answered: yes |

## 10. Next Meeting
- On demand.

## 11. Customer Confirmation
| Field | Value |
|---|---|
| Summary sent on | not sent; the Product Owner reviews the minutes directly |
| Confirmed on | pending |
| Reference | this document |
| Corrections received | none |
