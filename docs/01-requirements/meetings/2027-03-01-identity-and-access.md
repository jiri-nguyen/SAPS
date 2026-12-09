---
id: MTG-20270301-17
title: "MTG-20270301-17 — Identity and access: group authenticator, suppliers, roles and company onboarding"
status: draft            # draft | in-review | approved
owner: "Solution Architect (our company)"
reviewers: ["Solution Architect (our company)"]
last_updated: 2027-03-01
related: [MTG-20270301-3, DEC-087, DEC-088, ADR-0017, DEC-083, DEC-084, DEC-085, DEC-086, SCP-IN-25, SCP-OUT-17, NFR-SEC-002, RSK-04, DEC-026, DEC-049, DEC-054, DEC-056, DEC-059, DEC-061, ADR-0009, ADR-0010, ADR-0011, ADR-0015, ADR-0016, SCP-IN-12, SCP-IN-18, SCP-IN-20, NFR-SEC-001]
---

# MTG-20270301-17 — Identity and access: group authenticator, suppliers, roles and company onboarding

> **Assumption:** this meeting took place on the same project day as the other Phase 2 meetings (2027-03-01); the
> answers were given in a written exchange. To be confirmed by the Solution Architect (our company).

## 1. Meeting Info
| Field | Value |
|---|---|
| Date | 2027-03-01 |
| Time | TBD |
| Type | design review |
| Channel | written exchange |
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
| [MTG-20270301-3](2027-03-01-tenancy-and-identity.md) #Q1 | Data residency per country | Still open |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q1 | Go-live date and budget | Still open |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q4 | Kickoff Q8 – Q12: NFR targets, peaks, retention, load test, UI language | Still open |
| [MTG-20270301-9](2027-03-01-po-invoice-posting-and-matching.md) #A4 | Demo scenario catalog (SAPS-47) | On hold |
| [MTG-20270301-15](2027-03-01-approval-routes.md) #Q18 | Priority of SCP-IN-24 and whether it is part of the Phase 2 demo | Still open |
| [MTG-20270301-16](2027-03-01-mulesoft-mcp-tools.md) #A4, #Q1 – #Q5 | MuleSoft MCP Tools and APIs: list, schemas, connection, per-company endpoints, idempotency, batch reads | Still open |

## 4. Agenda
1. Current sign-in and authorization design (ADR-0009, ADR-0010, ADR-0011)
2. New identity requirements: the group's authenticator, supplier access, new roles
3. Authorization in Keycloak or in the SAPS Database
4. Onboarding of a group company

## 5. Discussion

### 5.1 Current design
- The Solution Architect summarized the current design: Keycloak with one realm and a group per company; realm roles
  Accounting Member and Accounting Manager; the SAPS API is a confidential OpenID Connect client and keeps a server-side
  session in an HttpOnly cookie (backend for frontend); row-level security per company; users and roles are managed in the
  Keycloak admin console ([DEC-054](../decision-log.md#dec-054), [ADR-0010](../../02-architecture/adr/0010-use-one-keycloak-realm-with-company-groups.md), [ADR-0011](../../02-architecture/adr/0011-sign-in-through-keycloak-with-a-server-side-session.md)).

### 5.2 New identity requirements (Product Owner)
- Keycloak stays the identity broker between the group's common authenticator ("Group Authenticator") and the application.
- The Group Authenticator is a product other than Microsoft Entra ID. Users sign in there with a **Global ID and password**
  or with an **e-mail address and password**. It supports OpenID Connect and SAML 2.0; the protocol is chosen per need.
- The Group Authenticator returns the e-mail address, the Global ID and the name of the user. The Global ID never changes.
  Whether it supports back-channel logout is not known (→ Q1).
- The application serves the companies of the group and must also let **suppliers** sign in.
- Roles are redesigned: Platform Admin, Accounting Manager, Accounting Member. The Product Owner accepted a fourth role,
  **Supplier User**, for supplier contacts.
- An employee belongs to exactly one company (no shared service center working for several companies).
- A supplier that works with several group companies uses one account and switches between the companies.
- Only an Accounting Manager invites supplier contacts.
- Suppliers will ask questions to the accounting team through the web portal; this feature comes later. In Phase 2 nothing
  is built for suppliers; the role and the data model are prepared only.
- The Platform Admin does not need access to invoice data for now.
- An Accounting Manager may add other Accounting Managers.

### 5.3 Authorization in Keycloak or in the SAPS Database
- The Solution Architect compared both places:
  - **In Keycloak** (groups and roles, or Keycloak Authorization Services): IT manages access in one place and tokens carry
    the permissions. But Accounting Managers would need a SAPS service account with realm-wide user administration rights
    (a compromised SAPS could change any user, including Platform Admins); company and vendor scopes multiply the groups;
    rules such as "the last Accounting Manager" or "the only approver of a level" span two systems without one transaction;
    a removed role stays in the token until it expires; and the configuration must move if the identity provider changes.
  - **In the SAPS Database**: memberships, roles and vendor scopes live next to the business data, in the same transaction,
    under row-level security; a change applies at the next request; the identity provider can change without effect.
- Proposal, agreed: **Keycloak authenticates; the SAPS Database authorizes.** The only exception is the Platform Admin,
  granted in Keycloak by group IT, so that a flaw in the application cannot create a Platform Admin
  ([ADR-0015](../../02-architecture/adr/0015-authorize-users-in-the-saps-database.md)).
- Keycloak brokers the Group Authenticator (OpenID Connect preferred, SAML 2.0 when required) and holds local accounts for
  supplier contacts with mandatory multi-factor authentication, in the same realm
  ([ADR-0016](../../02-architecture/adr/0016-broker-the-group-authenticator-and-host-supplier-accounts.md)).
- For the Phase 2 demo, a second Keycloak realm simulates the Group Authenticator (username = Global ID, sign-in with the
  username or the e-mail address); both an OpenID Connect and a SAML connection are shown.
- Risks named by the Solution Architect: a leaver disabled in the Group Authenticator keeps an open SAPS session until it
  times out, unless back-channel logout exists (→ Q1, RSK-04); an Accounting Manager can grant the Manager role
  without a second person (mitigated by an audit log and a notification to the other Managers and the Platform Admins).

### 5.4 Onboarding of a group company (proposal by the Solution Architect, based on the Product Owner's outline)
1. Prerequisites outside SAPS: the employees have accounts in the Group Authenticator; the company has a mailbox and an
   ERP company code in MuleSoft.
2. The Platform Admin registers the company: name, code, country, time zone, e-mail domain(s), mailbox, ERP company code.
   The company starts in status **Onboarding**.
3. The Platform Admin names the first Accounting Manager by e-mail address. The address must belong to a domain of the
   company. SAPS records an invitation; no account is created, because the person already exists in the Group Authenticator.
4. At the first sign-in the invitation is matched by the verified e-mail address and the Global ID is bound to the account;
   later sign-ins match the Global ID.
5. The Accounting Manager adds members (e-mail address and role), including other Accounting Managers.
6. The Accounting Manager configures the company: matching settings, processing calendar, approval routes.
7. Go-live: when a readiness checklist passes (at least one Accounting Manager, approval routes complete, mailbox and ERP
   connection checked), the company becomes **Active** and the mailbox intake starts.
8. Later (supplier portal): the Accounting Manager invites supplier contacts for a vendor of the company.
- Leavers and movers: an Accounting Manager deactivates a member; the member's sessions end at once. A member who is the
  only approver of a level or who holds claimed invoices must be replaced first. The last Accounting Manager cannot be
  removed. A suspended company cannot be used by anyone.

### 5.5 Follow-up answers (same day)
- Roles stay separate: the Accounting Manager is **not** a superset of the Accounting Member (no upload, no exception
  handling), as in the PoC. Asked by the Solution Architect; the Product Owner keeps the current permissions.
- Only a **Platform Admin** grants the Accounting Manager role, demotes an Accounting Manager and deactivates an Accounting
  Manager. The Accounting Manager manages Accounting Members only. This replaces "an Accounting Manager may add other
  Accounting Managers" (§5.2, D3).
- Only a **Platform Admin** switches a company to Active (go-live) (Q7).
- A company has exactly **one** e-mail domain (Q4; [DEC-061](../decision-log.md#dec-061) stays).
- An invitation is valid for **7 days** (Q6).
- SAPS-56, SAPS-57 and SAPS-58 are part of the Phase 2 demo; order SAPS-57 → SAPS-58 → SAPS-56 (Q5).
- A Platform Admin account holds no membership; a person who is both uses two accounts.
- A suspended company: queued invoice jobs (matching, posting) finish; new intake and sign-in stop.
- No upload in an Onboarding company; invoices enter only Active companies.

## 6. Decisions
| # | Decision | Decided by | Logged as |
|---|---|---|---|
| D1 | Keycloak stays the identity broker. The Group Authenticator (not Microsoft Entra ID) is connected to Keycloak through OpenID Connect or SAML 2.0, as needed; users sign in there with Global ID or e-mail address and password. It returns e-mail, Global ID and name; the Global ID never changes | Product Owner (Customer) | [DEC-084](../decision-log.md#dec-084) |
| D2 | Roles: Platform Admin, Accounting Manager, Accounting Member, and Supplier User for supplier contacts | Product Owner (Customer) | [DEC-083](../decision-log.md#dec-083) |
| D3 | The Platform Admin registers a company and names its first Accounting Manager; the Accounting Manager manages the members of the company, including other Accounting Managers. The Platform Admin has no access to invoice data | Product Owner (Customer) | [DEC-083](../decision-log.md#dec-083) |
| D4 | Keycloak authenticates; memberships, roles and vendor scopes live in the SAPS Database; the Platform Admin is granted in Keycloak | Product Owner (Customer), on a proposal by the Solution Architect | [DEC-085](../decision-log.md#dec-085) |
| D5 | An employee belongs to exactly one company; a supplier contact may work with several companies through one account and a company switcher | Product Owner (Customer) | [DEC-086](../decision-log.md#dec-086) |
| D6 | Only an Accounting Manager invites supplier contacts. Supplier features (sign-in, questions to the accounting team) come after Phase 2; Phase 2 prepares the role and the data model only | Product Owner (Customer) | [DEC-086](../decision-log.md#dec-086) |
| D7 | The Phase 2 demo simulates the Group Authenticator with a second Keycloak realm and shows both an OpenID Connect and a SAML connection | Product Owner (Customer), on a proposal by the Solution Architect | [DEC-084](../decision-log.md#dec-084) |
| D8 | Only a Platform Admin grants, removes or deactivates the Accounting Manager role and switches a company to Active; the Accounting Manager manages Accounting Members only; the Accounting Manager is not a superset of the Accounting Member; a Platform Admin account holds no membership. Changes D3 | Product Owner (Customer) | [DEC-087](../decision-log.md#dec-087) |
| D9 | One e-mail domain per company; invitations valid 7 days; a suspended company finishes queued invoice jobs; no invoice intake before go-live | Product Owner (Customer) | [DEC-087](../decision-log.md#dec-087) |
| D10 | SAPS-56, SAPS-57 and SAPS-58 are in the Phase 2 demo, built in the order SAPS-57, SAPS-58, SAPS-56 | Product Owner (Customer); order by the Solution Architect | [DEC-088](../decision-log.md#dec-088) |

## 7. Requirements Captured
| # | Information / requirement | Type | Proposed target | Status |
|---|---|---|---|---|
| R1 | Four roles (D2) with the permissions of ADR-0015 | Scope | [SCP-IN-12](../scope.md#31-functional-capabilities) changed | logged |
| R2 | Sign-in through the Group Authenticator brokered by Keycloak; users, memberships and roles managed in the SAPS Web App, not in the Keycloak admin console (D1, D3, D4) | Scope | [SCP-IN-18](../scope.md#31-functional-capabilities) changed | logged |
| R3 | Company onboarding by the Platform Admin and member management by the Accounting Manager (§5.4 steps 1 – 7, leavers and movers) | Scope | [SCP-IN-25](../scope.md#31-functional-capabilities); [SAPS-57](https://linear.app/jiringuyen/issue/SAPS-57), [SAPS-58](https://linear.app/jiringuyen/issue/SAPS-58) | logged |
| R4 | "A user belongs to one company" applies to employees; supplier contacts may have several companies (D5) | Scope | [SCP-IN-20](../scope.md#31-functional-capabilities) changed | logged |
| R5 | Supplier portal: supplier sign-in, company switcher, questions to the accounting team (D6) — after Phase 2 | Scope | [SCP-OUT-17](../scope.md#4-out-of-scope) | logged |
| R6 | Sign-in through the Group Authenticator via Keycloak; no passwords in the SAPS Database; supplier accounts with multi-factor authentication; every function requires an active membership (or the Platform Admin role) | NFR | [NFR-SEC-001](../nfr.md#nfr-sec-001) changed (nfr 0.6) | logged |
| R7 | Changes of companies, memberships and roles are recorded in an audit log (proposal by the Solution Architect) | NFR | [NFR-SEC-002](../nfr.md#nfr-sec-002) | logged |
| R8 | Simulated Group Authenticator with OpenID Connect and SAML connections in the demo (D7) | Scope | SCP-IN-10 changed; [SAPS-56](https://linear.app/jiringuyen/issue/SAPS-56) | logged |
| R9 | A leaver disabled in the Group Authenticator may keep an open SAPS session until it times out | Risk | [RSK-04](../../02-architecture/arc42/11-risks-and-technical-debt.md#rsk-04) | logged |
| R10 | Member management split: Platform Admin for the Accounting Manager role, Accounting Manager for Accounting Members; go-live by the Platform Admin only (D8, D9) | Scope | [SCP-IN-25](../scope.md#31-functional-capabilities) changed (scope 0.17); [ADR-0017](../../02-architecture/adr/0017-authorize-users-with-platform-managed-managers.md) | logged |

### 7.1 Conflicts with existing items
| Existing item | Conflict | Proposal |
|---|---|---|
| [DEC-054](../decision-log.md#dec-054) | Users and roles in the Keycloak admin console; no user screens; no administrator who sees all companies | Superseded by DEC-083 and DEC-085 |
| [DEC-059](../decision-log.md#dec-059) / [ADR-0010](../../02-architecture/adr/0010-use-one-keycloak-realm-with-company-groups.md) | Company groups and realm roles in Keycloak decide the company and the role | Superseded by DEC-085 / [ADR-0015](../../02-architecture/adr/0015-authorize-users-in-the-saps-database.md); one realm stays ([ADR-0016](../../02-architecture/adr/0016-broker-the-group-authenticator-and-host-supplier-accounts.md)) |
| [DEC-061](../decision-log.md#dec-061) | One shared Microsoft Entra ID | Superseded by DEC-084 (Group Authenticator); one e-mail domain per company stays |
| [DEC-056](../decision-log.md#dec-056) | One company per user | Refined by DEC-086: per employee; supplier contacts may have several |
| [ADR-0011](../../02-architecture/adr/0011-sign-in-through-keycloak-with-a-server-side-session.md) "Who the user is" | Acceptance by exactly one company group and one realm role in the token | Replaced by the membership check of ADR-0015; the rest of ADR-0011 stays |
| [NFR-SEC-001](../nfr.md#nfr-sec-001) | Mentions Microsoft Entra ID and "exactly one company and exactly one role" | New nfr.md version |
| [DEC-050](../decision-log.md#dec-050), [DEC-052](../decision-log.md#dec-052) | New work in Phase 2 (onboarding, member management, broker demo) before the demo on 2027-08-30 | Priority to be confirmed (→ Q5) |

### 7.2 ADR needs
- [ADR-0015](../../02-architecture/adr/0015-authorize-users-in-the-saps-database.md) — authorization in the SAPS Database (accepted; supersedes ADR-0010).
- [ADR-0016](../../02-architecture/adr/0016-broker-the-group-authenticator-and-host-supplier-accounts.md) — broker the Group Authenticator and host supplier accounts in one realm (accepted).
- [ADR-0017](../../02-architecture/adr/0017-authorize-users-with-platform-managed-managers.md) — authorization with the administration model of D8 (accepted; supersedes ADR-0015).

### 7.3 Decision log entries
| ID | Title | From | Supersedes |
|---|---|---|---|
| [DEC-083](../decision-log.md#dec-083) | `[CR]` Four roles; company onboarding and member management in the SAPS Web App | D2, D3 | DEC-054 |
| [DEC-084](../decision-log.md#dec-084) | Group Authenticator brokered by Keycloak through OpenID Connect or SAML; simulated in the demo | D1, D7 | DEC-061 (identity provider part) |
| [DEC-085](../decision-log.md#dec-085) | Authorization in the SAPS Database; Platform Admin granted in Keycloak (ADR-0015) | D4 | DEC-059 (groups and roles part) |
| [DEC-086](../decision-log.md#dec-086) | `[CR]` Supplier access: Supplier User role, invited by the Accounting Manager, company switcher; built after Phase 2 | D5, D6 | DEC-056 (refined) |
| [DEC-087](../decision-log.md#dec-087) | `[CR]` Platform Admin manages the Accounting Manager role and go-live; onboarding details | D8, D9 | [DEC-083](../decision-log.md#dec-083) (partly) |
| [DEC-088](../decision-log.md#dec-088) | SAPS-56 … SAPS-58 in the Phase 2 demo; build order | D10 | — |

## 8. Action Items
| # | Action | Owner | Due | Status |
|---|---|---|---|---|
| A1 | Confirm the proposals of §7; record DEC-083 … DEC-086, scope 0.16, nfr 0.6, RSK-04; decide ADR-0015 and ADR-0016 | Solution Architect (our company) | next | done: DEC-083 … DEC-086 logged, scope 0.16, nfr 0.6, RSK-04; ADR-0015 and ADR-0016 accepted |
| A2 | Ask group IT whether the Group Authenticator supports back-channel logout (OpenID Connect) or single logout (SAML), and whether it verifies e-mail addresses (Q1, Q2) | Product Owner (Customer) | before the connection to the real Group Authenticator | open |
| A3 | Create the Linear issues SAPS-56, SAPS-57, SAPS-58 (list below) | Solution Architect (our company) | after A1 | open |
| A4 | Confirm DEC-087 and DEC-088; change SCP-IN-25 and the glossary; update the specs of SAPS-57 and SAPS-58 | Solution Architect (our company) | next | done: DEC-087, DEC-088, scope 0.17, glossary; ADR-0017 accepted |

Linear issues proposed for A3:
| Key | Title |
|---|---|
| SAPS-56 | Broker a simulated Group Authenticator through OpenID Connect and SAML |
| SAPS-57 | Authorization in the SAPS Database: memberships, permissions, Platform Admin |
| SAPS-58 | Company onboarding and member management |

## 9. Open Questions
| # | Question | Proposal (Solution Architect) | Owner | Due | Status |
|---|---|---|---|---|---|
| Q1 | Does the Group Authenticator support back-channel logout (OpenID Connect) or single logout (SAML)? | If not: limit the Keycloak session of brokered users to the SAPS absolute timeout and rely on deactivation in SAPS | Product Owner (Customer), group IT | TBD | open |
| Q2 | Does the Group Authenticator verify the e-mail addresses it returns? | Required: invitations are matched by e-mail address at the first sign-in | Product Owner (Customer), group IT | TBD | open |
| Q3 | Which protocol is used with the real Group Authenticator? | OpenID Connect, unless group IT requires SAML | Product Owner (Customer), group IT | before the connection to the real Group Authenticator | open |
| Q4 | May a company have more than one e-mail domain (for example after a rename)? | Yes: a list of domains per company | Product Owner (Customer) | TBD | answered: no, exactly one domain → D9 |
| Q5 | Priority of SAPS-56 … SAPS-58 and whether they are part of the Phase 2 demo | SAPS-57 and SAPS-58 before the demo; SAPS-56 as part of the sign-in demo | Product Owner (Customer) | TBD | answered: all three in the demo → D10 |
| Q6 | How long is an invitation valid? | TBD days; an Accounting Manager can send it again | Product Owner (Customer) | TBD | answered: 7 days → D9 |
| Q7 | Who switches a company to Active: the Accounting Manager, the Platform Admin, or both? | Both, after the readiness checklist passes | Product Owner (Customer) | TBD | answered: Platform Admin only → D8 |

## 10. Next Meeting
- On demand.

## 11. Customer Confirmation
| Field | Value |
|---|---|
| Summary sent on | not sent; the Product Owner reviews the minutes directly |
| Confirmed on | pending |
| Reference | this document |
| Corrections received | none |
