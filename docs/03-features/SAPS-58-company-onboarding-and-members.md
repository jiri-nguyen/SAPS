---
id: "SAPS-58"
title: "SAPS-58 — Company onboarding and member management"
status: draft            # draft | in-review | approved | deprecated
owner: "Claude Code (developer)"
reviewers: ["Solution Architect / Tech Lead (our company)"]
last_updated: 2027-03-01
related: [SCP-IN-25, SCP-IN-19, SCP-IN-24, DEC-083, DEC-085, DEC-087, DEC-088, DEC-055, DEC-061, DEC-077, DEC-079, NFR-SEC-001, NFR-SEC-002, ADR-0009, ADR-0012, ADR-0017, SAPS-45, SAPS-55, SAPS-57, MTG-20270301-17]
---

# SAPS-58 — Company onboarding and member management

## 1. Summary
A Platform Admin registers a group company, manages its Accounting Managers and starts the company (go-live) when a
readiness checklist passes. The Accounting Manager manages the Accounting Members of the company in the SAPS Web App
([DEC-083](../01-requirements/decision-log.md#dec-083); [MTG-20270301-17](../01-requirements/meetings/2027-03-01-identity-and-access.md) §5.4, §5.5, D8, D9).
Until now companies came from the seed and users from the Keycloak admin console. This issue builds on the memberships,
invitations and permissions of [SAPS-57](SAPS-57-authorization-and-memberships.md).

| Item | Value |
|---|---|
| Linear | [SAPS-58](https://linear.app/jiringuyen/issue/SAPS-58) |
| Use cases | Register a company, Manage Accounting Managers, Manage members (new; arc42 §1 with the implementation) |
| Scope items | [SCP-IN-25](../01-requirements/scope.md#31-functional-capabilities) |
| Target release | Phase 2 demo 2027-08-30 (MTG-20270301-17 D10) |

## 2. Requirements

### 2.1 Business Rules
| ID | Rule | Source |
|---|---|---|
| BR-01 | A Platform Admin registers a company with name, code, time zone, e-mail domain and mailbox address. Name, code, domain and mailbox are unique across companies. A new company has status **Onboarding**. | DEC-083; one domain: [DEC-061](../01-requirements/decision-log.md#dec-061), MTG-20270301-17 D9 |
| BR-02 | A Platform Admin can change these fields, **suspend** an Onboarding or Active company and **reactivate** a Suspended one (back to its previous status). The code cannot change, because it selects the company's ERP data. | DEC-083 |
| BR-03 | Only a Platform Admin manages the **Accounting Manager role**: invites an Accounting Manager by e-mail, promotes an Accounting Member to Accounting Manager, demotes an Accounting Manager to Accounting Member, deactivates an Accounting Manager, and cancels an Accounting Manager invitation. | MTG-20270301-17 D8 |
| BR-04 | An Accounting Manager invites **Accounting Members** of the own company by e-mail address, deactivates them and cancels their invitations. No e-mail is sent: the person signs in with the Group Authenticator and the invitation is accepted at the first sign-in ([SAPS-57](SAPS-57-authorization-and-memberships.md) BR-06). | DEC-083, MTG-20270301-17 D8 |
| BR-05 | Every invitation: the e-mail address must belong to the company's domain; it is refused when the address already has an Invited or Active membership in the company, or an Active employee membership in another company; it is valid for 7 days, then the inviter invites again. | [DEC-086](../01-requirements/decision-log.md#dec-086), MTG-20270301-17 D9 |
| BR-06 | A deactivated member can be invited again (a new membership). | DEC-083 |
| BR-07 | The last active Accounting Manager of a company cannot be demoted or deactivated. | ADR-0017 |
| BR-08 | A member who is the only approver of a level of an approval route ([SAPS-55](SAPS-55-approval-routes.md)) cannot be deactivated until the route is changed. A member named on a level with other approvers is removed from that level. Invoices claimed by the member are released. | ADR-0017, [DEC-077](../01-requirements/decision-log.md#dec-077) |
| BR-09 | **withdrawn** — the in-app notification to the other Accounting Managers when the Manager role was granted by an Accounting Manager is no longer needed: only a Platform Admin grants it (BR-03); the grant is in the audit log (BR-13). | MTG-20270301-17 D8 |
| BR-10 | **Readiness checklist** of a company: at least one active Accounting Manager; every level of every approval route has at least one active approver (the default route counts, [DEC-079](../01-requirements/decision-log.md#dec-079)); a mailbox address is set; the ERP connection answers for the company code. The Accounting Manager sees the checklist to prepare the company; the Platform Admin sees it on the company page. | MTG-20270301-17 §5.4 |
| BR-11 | **Go-live:** only a Platform Admin switches an Onboarding company to **Active**, and only when the checklist passes. | MTG-20270301-17 D8 |
| BR-12 | Invoices enter only Active companies: the mailbox intake reads only their mailboxes, and upload is refused in Onboarding and Suspended companies. Members of an Onboarding company can sign in and configure it. In a suspended company, sign-in and new intake stop; queued invoice jobs (matching, posting) finish. | MTG-20270301-17 D9 |
| BR-13 | Every change of BR-01 – BR-08 and BR-11 writes an access audit entry ([NFR-SEC-002](../01-requirements/nfr.md#nfr-sec-002)). An Accounting Manager reads the entries of the own company; a Platform Admin reads the entries of all companies (no invoice data is in them). | NFR-SEC-002 |

### 2.2 Affected NFRs
| NFR | How this feature is affected |
|---|---|
| [NFR-SEC-001](../01-requirements/nfr.md#nfr-sec-001) | Deactivation and suspension end sessions at the next request (SAPS-57 BR-07). |
| [NFR-SEC-002](../01-requirements/nfr.md#nfr-sec-002) | Implemented for every access change; read operations for Accounting Managers and Platform Admins. |

### 2.3 Out of Scope
- Supplier contacts: invitations by e-mail, Keycloak accounts, vendor scope ([SCP-OUT-17](../01-requirements/scope.md#4-out-of-scope)).
- Sending e-mails; the invited person is told by the inviter.
- Searching people in the Group Authenticator's directory; the inviter types the e-mail address.
- Deleting companies; data retention is open ([MTG-20261205](../01-requirements/meetings/2026-12-05-poc-architecture-review.md) Q3).
- Changing matching settings, calendar and approval routes: existing screens ([SAPS-28](SAPS-28-matching-settings.md), [SAPS-52](SAPS-52-processing-calendar.md), [SAPS-55](SAPS-55-approval-routes.md)).

## 3. Design

### 3.1 Affected Building Blocks
| Container | Change | Description |
|---|---|---|
| SAPS Web App | modified | Platform area: Companies list, company form, company page (members with roles, Accounting Manager actions, readiness, go-live, suspend, audit). Company area: Members page for the Accounting Manager (Accounting Members, invitations, deactivation, access history) and a readiness banner while Onboarding |
| SAPS API | modified | Platform operations (`/v1/platform/companies…`), member operations (`/v1/members…`), readiness, audit read; BR-03 – BR-08 in an application service in one transaction |
| SAPS Worker | modified | Mailbox intake for Active companies only (today `is_active`) |
| SAPS Database | none beyond SAPS-57 | Uses Tenant, Membership, Invitation, AccessAuditEvent |

Design rules:
- **Platform operations** run without a company context; each statement that touches one company sets it for the
  transaction (row-level security, [ADR-0009](../02-architecture/adr/0009-isolate-tenant-data-in-a-shared-database.md)).
  They never read invoice tables. A Platform Admin sees the members of a company (name, e-mail, role, status) to choose
  Accounting Managers.
- **Member operations of the Accounting Manager** accept only Accounting Member memberships; a target with the Accounting
  Manager role is refused (`403 manager_by_platform_admin`).
- **ERP check** (BR-10) calls the ERP Data Port with the company code (one small read, for example the vendor list) with a
  short timeout; the result is shown, not stored.
- **Concurrency:** changes to Accounting Manager memberships lock the company's Accounting Manager memberships
  (`SELECT … FOR UPDATE`), so two Platform Admins cannot leave a company without a manager (BR-07).

### 3.2 Main Flow
```mermaid
sequenceDiagram
    autonumber
    actor PA as Platform Admin
    actor AM as Accounting Manager
    participant Web as SAPS Web App
    participant API as SAPS API
    participant DB as SAPS Database
    participant ERP as Mock MuleSoft

    PA->>Web: Register company
    Web->>API: POST /v1/platform/companies [HTTPS]
    API->>DB: Insert Tenant (Onboarding), audit entry [SQL]
    PA->>Web: Invite Accounting Manager by e-mail
    Web->>API: POST /v1/platform/companies/id/manager-invitations [HTTPS]
    API->>DB: Insert Membership (Invited) and Invitation, audit entry [SQL]
    Note over AM,API: First sign-in of the Accounting Manager accepts the invitation (SAPS-57)
    AM->>Web: Invite Accounting Members, set approval routes
    Web->>API: POST /v1/members [HTTPS]
    API->>DB: Insert Membership (Invited) and Invitation, audit entry [SQL]
    PA->>Web: Open the company page
    Web->>API: GET /v1/platform/companies/id/readiness [HTTPS]
    API->>DB: Count managers, check route approvers and mailbox [SQL]
    API->>ERP: Read vendors of the company code [MCP/HTTP]
    API-->>Web: Checklist with one result per item
    PA->>Web: Go live
    Web->>API: POST /v1/platform/companies/id/activation [HTTPS]
    alt Checklist fails
        API-->>Web: 409 with the failing items
    else Checklist passes
        API->>DB: Tenant status Active, audit entry [SQL]
        API-->>Web: 200
    end
```

Deactivating an Accounting Member:
```mermaid
sequenceDiagram
    autonumber
    actor AM as Accounting Manager
    participant Web as SAPS Web App
    participant API as SAPS API
    participant DB as SAPS Database

    AM->>Web: Deactivate member
    Web->>API: POST /v1/members/id/deactivation [HTTPS]
    API->>DB: Read the membership, routes and claims [SQL]
    alt Target is an Accounting Manager
        API-->>Web: 403 manager_by_platform_admin
    else Only approver of a level
        API-->>Web: 409 only_approver with the levels
    else Allowed
        API->>DB: Membership Deactivated, remove from route levels, release claims, audit entry [SQL]
        API-->>Web: 200
    end
    Note over API,DB: The member's next request ends the session (SAPS-57 BR-07)
```

### 3.3 Edge Cases & Error Handling
| ID | Case | Expected behavior | Response / signal |
|---|---|---|---|
| EC-01 | Company name, code, domain or mailbox already used | Not saved; field named | `409` problem+json with `field` |
| EC-02 | Invitation e-mail not in the company's domain | Refused | `422` `wrong_domain` |
| EC-03 | E-mail already Invited or Active in the company, or Active in another company | Refused | `409` `already_member` / `member_of_other_company` |
| EC-04 | Platform Admin demotes or deactivates the last active Accounting Manager | Refused | `409` `last_manager` |
| EC-05 | Deactivate the only approver of a level (by either role) | Refused; levels listed | `409` `only_approver` |
| EC-06 | Accounting Manager acts on an Accounting Manager membership or invitation | Refused | `403` `manager_by_platform_admin` |
| EC-07 | Go-live with a failing checklist item | Status unchanged | `409` with items |
| EC-08 | ERP connection unreachable during the checklist | Item failed "ERP not reachable"; others shown | `200` checklist |
| EC-09 | Upload into an Onboarding or Suspended company | Refused | `409` `company_not_active` |
| EC-10 | Suspend a company with open sessions and queued jobs | Sessions end at the next request; mailbox intake stops; queued jobs finish | `401` for members |
| EC-11 | Cancel an invitation that was just accepted | Refused; the member is Active and can be deactivated instead | `409` |
| EC-12 | Accounting Manager acts on a membership of another company | Not found (row-level security) | `404` |
| EC-13 | Invitation older than 7 days | Shown as Expired; not accepted at sign-in | — |

### 3.4 API Changes
Contract [saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml) goes to **0.16.0** (new operations only).

| operationId | Method & path | Permission | Change | Breaking |
|---|---|---|---|---|
| `listCompanies` | GET /v1/platform/companies | `tenant.manage` | new: companies with status, domain, manager count | No |
| `createCompany` | POST /v1/platform/companies | `tenant.manage` | new | No |
| `getCompany` | GET /v1/platform/companies/{companyId} | `tenant.manage` | new | No |
| `updateCompany` | PATCH /v1/platform/companies/{companyId} | `tenant.manage` | new | No |
| `suspendCompany` / `reactivateCompany` | POST / DELETE /v1/platform/companies/{companyId}/suspension | `tenant.manage` | new | No |
| `getCompanyReadinessAsPlatformAdmin` | GET /v1/platform/companies/{companyId}/readiness | `tenant.manage` | new: checklist of BR-10 | No |
| `activateCompany` | POST /v1/platform/companies/{companyId}/activation | `tenant.manage` | new: go-live | No |
| `listCompanyMembersAsPlatformAdmin` | GET /v1/platform/companies/{companyId}/members | `manager.manage` | new: all memberships with role and status | No |
| `inviteCompanyManager` | POST /v1/platform/companies/{companyId}/manager-invitations | `manager.manage` | new | No |
| `changeMemberRole` | PATCH /v1/platform/companies/{companyId}/members/{membershipId} | `manager.manage` | new: Member ↔ Manager | No |
| `deactivateMemberAsPlatformAdmin` | POST /v1/platform/companies/{companyId}/members/{membershipId}/deactivation | `manager.manage` | new: any membership, BR-07, BR-08 | No |
| `cancelInvitationAsPlatformAdmin` | DELETE /v1/platform/companies/{companyId}/members/{membershipId} | `manager.manage` | new: only while Invited | No |
| `listPlatformAuditEvents` | GET /v1/platform/audit-events | `audit.read` | new: entries of all companies, filter by company and action, paged | No |
| `getCompanyProfile` | GET /v1/company | `tenant.read` | new: own company, status | No |
| `getCompanyReadiness` | GET /v1/company/readiness | `member.manage` | new: checklist of BR-10 | No |
| `listMembers` | GET /v1/members | `member.manage` | new: Accounting Members (Invited, Active, Deactivated) and the Accounting Managers (read only) | No |
| `inviteMember` | POST /v1/members | `member.manage` | new: Accounting Member only | No |
| `deactivateMember` | POST /v1/members/{membershipId}/deactivation | `member.manage` | new: Accounting Member only | No |
| `cancelInvitation` | DELETE /v1/members/{membershipId} | `member.manage` | new: Accounting Member invitation, only while Invited | No |
| `listCompanyAuditEvents` | GET /v1/audit-events | `audit.read` | new: entries of the own company, paged | No |
| `uploadInvoice` | POST /v1/invoices | `invoice.upload` | `409 company_not_active` added | No |

### 3.5 Event Changes
None.

### 3.6 Data Model Changes
No schema change beyond SAPS-57. New audit actions: `COMPANY_CREATED`, `COMPANY_UPDATED`, `COMPANY_SUSPENDED`,
`COMPANY_REACTIVATED`, `COMPANY_ACTIVATED`, `MEMBER_INVITED`, `INVITATION_CANCELLED`, `INVITATION_ACCEPTED` (SAPS-57),
`MEMBER_ROLE_CHANGED`, `MEMBER_DEACTIVATED`.

### 3.7 Security & Permissions
- Roles: Platform Admin — companies, go-live, the Accounting Manager role, all audit entries; Accounting Manager — the
  Accounting Members of the own company, readiness, the company's audit entries; Accounting Member and Supplier User —
  none of these operations.
- Authorization check: `require_permission` (SAPS-57) plus row-level security for the company; BR-03 – BR-08 in one
  transaction in the application service.
- Sensitive data: member e-mail addresses (Restricted) are shown only to the company's Accounting Managers and to Platform Admins.
- Audit: BR-13.

### 3.8 Configuration & Feature Flags
| Key | Purpose | Default | Per environment |
|---|---|---|---|
| `ERP_READINESS_TIMEOUT_SECONDS` | Timeout of the ERP check of the checklist | 5 | — |
| `INVITATION_VALIDITY_DAYS` | Validity of an invitation (SAPS-57) | 7 | — |

### 3.9 Observability
- Logs: one line per audit action (`access_changed` with action and target IDs, no e-mail addresses).
- Alerts: none.

## 4. Rollout & Rollback
1. Deploy after SAPS-57. The demo companies stay Active (migrated in SAPS-57); the seed keeps creating them.
2. The demo Platform Admin can register a fourth company in the demo.

**Rollback:** revert the pull request; companies and memberships created through the screens stay and keep working with SAPS-57.

## 5. Test Scenarios
| ID | Scenario | Level | Covers |
|---|---|---|---|
| TS-01 | Register, change, suspend and reactivate a company; unique fields | Integration | BR-01, BR-02, EC-01 |
| TS-02 | Platform Admin: invite a manager, promote, demote, deactivate, cancel; last manager; concurrent demotion | Integration | BR-03, BR-07, EC-04 |
| TS-03 | Accounting Manager: invite, deactivate and cancel Accounting Members; refused on Accounting Managers | Integration | BR-04, EC-06 |
| TS-04 | Invitation rules: domain, duplicates, other company, expiry after 7 days, invite again after deactivation | Integration | BR-05, BR-06, EC-02, EC-03, EC-13 |
| TS-05 | Deactivation with route levels and claims: only approver refused; other levels updated; claims released | Integration | BR-08, EC-05 |
| TS-06 | Readiness checklist per item, ERP down; go-live by the Platform Admin only | Integration | BR-10, BR-11, EC-07, EC-08 |
| TS-07 | Upload and mailbox intake only for Active companies; suspension ends sessions and lets queued jobs finish | Integration | BR-12, EC-09, EC-10 |
| TS-08 | One audit entry per action; Accounting Manager sees own company only; Platform Admin sees all; Platform Admin cannot read invoices | Integration | BR-13, EC-12 |
| TS-09 | Web App: platform screens, members page, readiness banner, error messages per code | Unit (Web App) | BR-01 – BR-12 |
| TS-10 | Compose smoke: Platform Admin registers a company and invites a manager; the manager signs in and invites a member; the Platform Admin goes live; a mail to the new mailbox is imported | E2E | BR-01 – BR-12 |

## 6. Decisions
| Decision | Rationale | ADR |
|---|---|---|
| Only the Platform Admin manages the Accounting Manager role and go-live | Decided by the Product Owner (MTG-20270301-17 D8); a manager cannot grant itself or others more rights | — |
| No e-mail to invited employees | They already have a group account; SAPS has no outbound mail yet; the inviter tells them | — |
| Claims of a deactivated member are released; sole approvers block deactivation | A claim is only a lock; an approval level without an approver would stop invoices | — |
| A Platform Admin may invite a manager at any time | Recovery when all managers of a company left, without database work | — |
| Invoices enter only Active companies | Go-live is the start of processing; members can still prepare the company (MTG-20270301-17 D9) | — |

## 7. Open Questions
None. Answered in [MTG-20270301-17](../01-requirements/meetings/2027-03-01-identity-and-access.md) §5.5: go-live (D8),
one domain, invitation validity, suspension, no upload before go-live (D9).

## 8. Documentation Checklist
- [ ] API spec 0.16.0
- [ ] Glossary: Readiness checklist, Go-live
- [ ] arc42 §1 use cases and use case diagram (Register a company, Manage Accounting Managers, Manage members); C4 L1/L2 Platform Admin
- [ ] arc42 §6: onboarding scenario (index row linking §3.2 here)
- [ ] Release notes entry prepared
