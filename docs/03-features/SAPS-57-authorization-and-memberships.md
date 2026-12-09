---
id: "SAPS-57"
title: "SAPS-57 — Authorization in the SAPS Database: memberships, permissions, Platform Admin"
status: draft            # draft | in-review | approved | deprecated
owner: "Claude Code (developer)"
reviewers: ["Solution Architect / Tech Lead (our company)"]
last_updated: 2027-03-01
related: [MTG-20270301-17, UC-01, SCP-IN-12, SCP-IN-18, SCP-IN-20, SCP-IN-25, DEC-083, DEC-084, DEC-085, DEC-086, DEC-087, DEC-088, NFR-SEC-001, NFR-SEC-002, NFR-MAINT-001, ADR-0009, ADR-0011, ADR-0017, ADR-0016, SAPS-41, SAPS-44, SAPS-55, SAPS-56, SAPS-58, RSK-04]
---

# SAPS-57 — Authorization in the SAPS Database: memberships, permissions, Platform Admin

## 1. Summary
The company and the role of a user stop coming from Keycloak groups and realm roles. They come from **memberships** in the
SAPS Database, and each role maps to a fixed set of **permissions** that the operations declare
([ADR-0017](../02-architecture/adr/0017-authorize-users-with-platform-managed-managers.md)). Keycloak only proves who the user is.
The one exception is the **Platform Admin**, granted through the Keycloak group `/platform-admins`.
This issue builds the model, the sign-in rules, the permission check and the migration of today's users. The screens that
create companies and members come with [SAPS-58](SAPS-58-company-onboarding-and-members.md).

| Item | Value |
|---|---|
| Linear | [SAPS-57](https://linear.app/jiringuyen/issue/SAPS-57) |
| Use cases | [UC-01 Sign in](../02-architecture/arc42/01-introduction-and-goals.md#use-cases) |
| Scope items | [SCP-IN-12](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-18](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-20](../01-requirements/scope.md#31-functional-capabilities), [SCP-IN-25](../01-requirements/scope.md#31-functional-capabilities) (model part) |
| Target release | Phase 2 demo 2027-08-30 |

## 2. Requirements

### 2.1 Business Rules
| ID | Rule | Source |
|---|---|---|
| BR-01 | Roles: Platform Admin, Accounting Manager, Accounting Member, Supplier User. Each role has the fixed permissions of §3.7. Supplier User exists in the model but no operation grants it access in Phase 2. | [DEC-083](../01-requirements/decision-log.md#dec-083), [DEC-086](../01-requirements/decision-log.md#dec-086) |
| BR-02 | A user is a **Platform Admin** when the token carries the group `/platform-admins`. A Platform Admin account holds no membership: with the group, memberships and invitations of the account are ignored, and a person who is both uses two accounts ([MTG-20270301-17](../01-requirements/meetings/2027-03-01-identity-and-access.md) D8). It reaches only platform operations and reads no invoice data. | [DEC-085](../01-requirements/decision-log.md#dec-085), ADR-0017 |
| BR-03 | Any other user needs an **active membership** in a company whose status is Onboarding or Active. The membership gives the company and the role. | ADR-0017 |
| BR-04 | An **employee** is a user whose token comes through the employee identity provider (`EMPLOYEE_IDP_ALIAS`, set by [SAPS-56](https://linear.app/jiringuyen/issue/SAPS-56)). An employee has at most one active membership, and the e-mail domain must be the domain of that company. | [DEC-086](../01-requirements/decision-log.md#dec-086), [DEC-061](../01-requirements/decision-log.md#dec-061) |
| BR-05 | At sign-in, the user account is found by issuer and subject, then by Global ID, and is created otherwise. E-mail, name and Global ID are updated from the token. An account whose Global ID differs from the token's is never linked by e-mail. | ADR-0017, [DEC-084](../01-requirements/decision-log.md#dec-084) |
| BR-06 | A user without an active membership may accept an **invited membership**: the token's e-mail is verified, equal (ignoring case) to the invitation's e-mail, the invitation has not expired, and BR-04 holds. The membership becomes Active and is bound to the user account. | ADR-0017 |
| BR-07 | The session stores the active membership (or the Platform Admin flag). Every request re-reads the membership and the company status. A deactivated membership, a changed role or a suspended company applies at the next request: the session ends (`401`) or, for a role change, the new role applies. | ADR-0017, [NFR-SEC-001](../01-requirements/nfr.md#nfr-sec-001) |
| BR-08 | Every operation declares `x-permissions`; the SAPS API allows a call only if the caller's role has all of them (`403` otherwise). Resource rules stay in the services: approver of the current level ([SAPS-55](SAPS-55-approval-routes.md)), owner of a claim. | ADR-0017 |
| BR-09 | Row-level security keeps the company dimension of [SAPS-41](SAPS-41-tenant-isolation.md). `membership` and `user_account` add a policy on the caller's own rows, used at sign-in before the company is known. `access_audit_event` is append-only for the application role. | ADR-0017, [ADR-0009](../02-architecture/adr/0009-isolate-tenant-data-in-a-shared-database.md) |
| BR-10 | Every change of a membership, an invitation, a role or a company writes one access audit entry: actor, action, target, old and new values, time (UTC). In this issue: the acceptance of an invitation at sign-in and the migration. | [NFR-SEC-002](../01-requirements/nfr.md#nfr-sec-002) |
| BR-11 | Today's users keep their company, role and history: the migration turns each `user_account` (company, role) into an active membership. | — |

### 2.2 Affected NFRs
| NFR | How this feature is affected |
|---|---|
| [NFR-SEC-001](../01-requirements/nfr.md#nfr-sec-001) | Implemented: membership check on every request; revocation at the next request. |
| [NFR-SEC-002](../01-requirements/nfr.md#nfr-sec-002) | Audit table and the entries of BR-10; the other entries come with SAPS-58. |
| [NFR-MAINT-001](../01-requirements/nfr.md#nfr-maint-001) | Only standard claims; claim names, the Platform Admin group and the employee alias are configuration. |

### 2.3 Out of Scope
- Screens and operations to register companies, invite members, change roles and deactivate ([SAPS-58](SAPS-58-company-onboarding-and-members.md)).
- Brokering the Group Authenticator and the `group-idp` demo realm ([SAPS-56](https://linear.app/jiringuyen/issue/SAPS-56)).
- Supplier features: supplier operations, company switcher, vendor row-level security, supplier invitations by e-mail
  ([SCP-OUT-17](../01-requirements/scope.md#4-out-of-scope)). The `vendor_code` column and the role value are prepared only.

## 3. Design

### 3.1 Affected Building Blocks
| Container | Change | Description |
|---|---|---|
| SAPS API | modified | Sign-in rules of BR-02 – BR-06 replace SAPS-44 BR-02; session with active membership; `require_permission` replaces `require_roles`; `getSession` returns role, company, Platform Admin flag and permissions |
| SAPS Worker | modified | Notification recipients by membership role instead of `user_account.role`; tenant status instead of `is_active` for mailbox and calendar jobs |
| SAPS Database | modified | New `membership`, `invitation`, `access_audit_event`; `user_account` loses `tenant_id` and `role`; `tenant` gets `status` |
| SAPS Web App | modified | Navigation and buttons from `permissions` of `getSession` instead of the role; new sign-in messages |
| Keycloak | modified | Realm `saps`: company groups and realm roles removed; group `/platform-admins` with one demo Platform Admin; groups mapper kept |

Design rules:
- **Domain:** `Role` gets `PLATFORM_ADMIN` and `SUPPLIER_USER`; new `Permission` enum and `ROLE_PERMISSIONS` map (§3.7) in
  `saps.domain`, no framework imports ([ADR-0001](../02-architecture/adr/0001-isolate-extraction-and-erp-behind-ports.md)).
  `identity.accept(...)` is rewritten for BR-02 – BR-06 and returns a `Principal` (user, company or platform, role).
- **Permission check:** `require_permission(*permissions)` reads the `Principal` of the request. A test reads the OpenAPI
  file and checks that every operation except the session operations declares `x-permissions` and that the router uses the same set.
- **Employee before SAPS-56:** while `EMPLOYEE_IDP_ALIAS` is empty, every non-Platform-Admin account counts as an employee
  (today's demo users are local Keycloak accounts). SAPS-56 sets the alias; from then on a local account is never an employee.
- **Refresh:** the Keycloak refresh of SAPS-44 BR-05 stays; it now re-checks only the Platform Admin group, the Global ID and
  the employee alias. Company and role come from the database on every request (BR-07).
- **Request context:** one query loads the session, the membership and the company status; the company is then set for
  row-level security as today (`tenant_session`). A Platform Admin session sets no company.

### 3.2 Main Flow
```mermaid
sequenceDiagram
    autonumber
    actor User as Accounting Member
    participant Web as SAPS Web App
    participant API as SAPS API
    participant KC as Keycloak
    participant DB as SAPS Database

    User->>Web: Sign in
    Web->>API: GET /v1/session/sign-in [HTTPS]
    API-->>Web: 302 to Keycloak
    Web->>KC: Authorization request [HTTPS]
    KC-->>Web: 302 to /v1/session/callback with code
    Web->>API: GET /v1/session/callback [HTTPS]
    API->>KC: Exchange code for tokens [OIDC/HTTPS]
    API->>DB: Find or create UserAccount by issuer and subject, then Global ID [SQL]
    alt Token has the Platform Admin group
        API->>DB: Create session with the Platform Admin flag [SQL]
        API-->>Web: 302 to returnTo, Set-Cookie saps_session
    else Employee or supplier
        API->>DB: Read the user's memberships and open invitations [SQL]
        alt No active membership and no matching invitation
            API-->>Web: 302 to /?signIn=no_access, no session
        else Company suspended or e-mail domain not of the company
            API-->>Web: 302 to /?signIn=reason, no session
        else Accepted
            API->>DB: Activate invited membership if any, write audit entry, create session [SQL]
            API-->>Web: 302 to returnTo, Set-Cookie saps_session
        end
    end
```

Every request after sign-in:
```mermaid
sequenceDiagram
    autonumber
    participant Web as SAPS Web App
    participant API as SAPS API
    participant DB as SAPS Database

    Web->>API: Request with saps_session [HTTPS]
    API->>DB: Load session, membership and company status [SQL]
    alt Session ended, membership not active or company suspended
        API->>DB: Revoke session [SQL]
        API-->>Web: 401
    else Role lacks a permission of the operation
        API-->>Web: 403
    else Allowed
        API->>DB: Set the company for row-level security, run the operation [SQL]
        API-->>Web: 2xx
    end
```

### 3.3 Edge Cases & Error Handling
| ID | Case | Expected behavior | Response / signal |
|---|---|---|---|
| EC-01 | No active membership and no matching invitation | No session | `302 /?signIn=no_access`; log `sign_in_refused` |
| EC-02 | Company of the membership is Suspended | No session | `302 /?signIn=company_suspended` |
| EC-03 | Employee e-mail domain is not the domain of the company (BR-04) | No session | `302 /?signIn=wrong_domain` |
| EC-04 | Invitation expired, or e-mail not verified | No session; the invitation stays expired | `302 /?signIn=no_access` |
| EC-05 | Employee has an active membership in company A and an invitation to company B | Sign-in into A; the invitation to B is not accepted and is logged for the Accounting Manager of B | `sign_in_conflict` log |
| EC-06 | Same e-mail, different Global ID (mailbox reused for a new person) | Not linked to the old account; a new account is created and must be invited | log `identity_conflict` |
| EC-07 | E-mail changed in the Group Authenticator | Same account, found by Global ID; e-mail updated | — |
| EC-08 | Membership deactivated or company suspended while a session is open | Next request ends the session | `401` |
| EC-09 | Role changed while a session is open | Next request uses the new role | `403` if the old permissions were needed |
| EC-10 | Platform Admin calls a company operation (for example `listInvoices`) | Refused | `403` |
| EC-11 | Platform Admin group removed in Keycloak | Next refresh ends the Platform Admin session | `401` |
| EC-12 | Keycloak unreachable at refresh | As SAPS-44 EC-08 | `503`, session kept |

### 3.4 API Changes
Contract [saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml) goes to **0.15.0**. Not breaking for the only
client (SAPS Web App), changed in the same release.

| operationId | Method & path | Change | Breaking | Spec |
|---|---|---|---|---|
| all operations with `x-roles` (22) | — | `x-roles` replaced by `x-permissions` (§3.7); same callers allowed as today | No | [saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml) |
| `getSession` | GET /v1/session | adds `isPlatformAdmin`, `permissions` (list), `company` may be null for a Platform Admin; `role` gets the new values | No | ″ |
| `completeSignIn` | GET /v1/session/callback | reasons `no_company` and `no_role` replaced by `no_access` and `company_suspended` | No | ″ |
| `listCompanyUsers` | GET /v1/users | users with an active Accounting Member or Accounting Manager membership of the company; description no longer refers to Keycloak (DEC-054 superseded) | No | ″ |

### 3.5 Event Changes
None.

### 3.6 Data Model Changes
| Entity | Change | Migration | Backward compatible |
|---|---|---|---|
| [Tenant](../02-architecture/data-model.md#tenant) | add `status` (`ONBOARDING`, `ACTIVE`, `SUSPENDED`; from `is_active`); drop `is_active`, `keycloak_group`; `email_domain` stays (one domain per company, D9 of [MTG-20270301-17](../01-requirements/meetings/2027-03-01-identity-and-access.md)) | `0016_memberships` | No (rollback restores the columns) |
| [UserAccount](../02-architecture/data-model.md#useraccount) | add `global_id` (unique, nullable), `idp_alias`, `user_type` (`EMPLOYEE`, `SUPPLIER`); drop `tenant_id`, `role`; not tenant-owned any more | same | No |
| Membership (new) | `id`, `tenant_id`, `user_account_id` (null while Invited), `role`, `vendor_code` (Supplier User only), `status` (`INVITED`, `ACTIVE`, `DEACTIVATED`), `created_at/by`, `activated_at`, `deactivated_at/by`; one row per `user_account` (company, role) | same | — |
| Invitation (new) | `id`, `membership_id`, `email` (lower case), `expires_at`, `token_hash` (null for employees; for supplier invitations later) | same | — |
| AccessAuditEvent (new) | `id`, `tenant_id` (null for platform events), `actor_user_account_id`, `action`, `target_type`, `target_id`, `before`, `after` (JSON), `occurred_at` | same | — |
| [UserSession](../02-architecture/data-model.md#usersession) | add `membership_id` (nullable), `is_platform_admin` | same | — |

Indexes and policies:
- Partial unique index: one Active employee membership per `user_account` (across companies); one non-Deactivated
  membership per (`tenant_id`, `user_account_id`).
- Row-level security: `membership`, `invitation`, `access_audit_event` by company (ADR-0009). Extra policy
  on `membership` and `user_account`: `user_account_id = app.user_id` (BR-09). `user_account` is visible when it has a
  membership in the current company or is the caller. `access_audit_event`: `INSERT` and `SELECT` only for `saps_app`.

### 3.7 Security & Permissions
Permissions per role ([ADR-0017](../02-architecture/adr/0017-authorize-users-with-platform-managed-managers.md) points here as the source; ✔¹ approver of the current level only, ✔² own claims only). The mapping lives in
`saps.domain` and is the only place that grants access.

| Permission | Operations (today) | Platform Admin | Accounting Manager | Accounting Member | Supplier User |
|---|---|:-:|:-:|:-:|:-:|
| `invoice.read` | listInvoices, getInvoice, downloadInvoiceFile, listInvoiceEvents, getAccountingValues | | ✔ | ✔ | |
| `invoice.upload` | uploadInvoice | | | ✔ | |
| `invoice.process` | updateInvoice, claimInvoice, resolveInvoiceExceptions, rejectInvoice | | | ✔ | |
| `invoice.approve` | decideInvoiceApproval | | ✔¹ | ✔¹ | |
| `claim.release` | releaseInvoiceClaim | | ✔ | ✔² | |
| `invoice.release-hold` | releaseInvoice | | ✔ | | |
| `notification.read` | listNotifications, markAllNotificationsRead, markNotificationRead | | ✔ | ✔ | |
| `calendar.read` | getProcessingCalendar | | ✔ | ✔ | |
| `settings.manage` | updateProcessingCalendar, getApprovalRoutes, updateApprovalRoute, getMatchingSettings, updateMatchingSettings | | ✔ | | |
| `member.read` | listCompanyUsers | | ✔ | | |
| `tenant.manage`, `manager.manage` | SAPS-58: companies, go-live, grant, remove and deactivate the Accounting Manager role | ✔ | | | |
| `member.manage` | SAPS-58: invite, deactivate Accounting Members, readiness checklist | | ✔ | | |
| `audit.read` | SAPS-58: platform entries (Platform Admin), company entries (Accounting Manager) | ✔ | ✔ | | |
| `tenant.read` | SAPS-58: own company profile | | ✔ | ✔ | |
| `supplier-access.manage` | after Phase 2 | | ✔ | | |

- Authorization check: `require_permission` in the SAPS API for the role; row-level security in the SAPS Database for the company.
- Sensitive data: e-mail and Global ID are Restricted; never logged with tokens.
- Audit: BR-10 entries; logs `sign_in_succeeded` (user, company or platform), `sign_in_refused` (reason), `sign_in_conflict`, `identity_conflict`.

Web App texts for the new reasons:

| Reason | Message |
|---|---|
| `no_access` | You have no access to Smart-AP-Suite yet. Ask the Accounting Manager of your company. |
| `company_suspended` | Your company is not active in Smart-AP-Suite. Ask your administrator. |

### 3.8 Configuration & Feature Flags
| Key | Purpose | Default | Per environment |
|---|---|---|---|
| `OIDC_GROUPS_CLAIM` | Claim with the Keycloak groups (Platform Admin) | `groups` | — |
| `OIDC_ROLES_CLAIM` | **removed** | — | — |
| `PLATFORM_ADMIN_GROUP` | Keycloak group that makes a Platform Admin | `/platform-admins` | — |
| `OIDC_GLOBAL_ID_CLAIM` | Claim with the Global ID | `global_id` | — |
| `OIDC_IDP_ALIAS_CLAIM` | Claim with the identity provider alias | `identity_provider` | — |
| `EMPLOYEE_IDP_ALIAS` | Alias of the employee identity provider; empty = every account is an employee (until SAPS-56) | empty | per environment |
| `INVITATION_VALIDITY_DAYS` | Validity of an invitation | 7 ([MTG-20270301-17](../01-requirements/meetings/2027-03-01-identity-and-access.md) D9) | — |

### 3.9 Observability
- Logs of §3.7; reasons are codes, never token content.
- Alerts: none.

## 4. Rollout & Rollback
1. Regenerate the realm export (`make keycloak-realm`): company groups and realm roles removed, `/platform-admins` with the
   demo Platform Admin added. Import it into Keycloak (`docker compose up -d --force-recreate keycloak`).
2. `docker compose up -d --build`: migration `0016` creates the new tables, turns users into memberships,
   and revokes all open sessions (the session shape changes); users sign in again.
3. The seed creates memberships instead of user roles.

**Rollback:** downgrade `0016` restores `tenant.is_active`, `email_domain`, `keycloak_group` and `user_account.tenant_id`,
`role` from the first active membership; memberships added after the upgrade beyond one per user are lost.
Restore the previous realm export.

## 5. Test Scenarios
| ID | Scenario | Level | Covers |
|---|---|---|---|
| TS-01 | `accept(...)`: Platform Admin group; active membership; invitation accepted; no membership; suspended company; wrong domain; expired invitation; unverified e-mail; second company for an employee | Unit | BR-02 – BR-06, EC-01 – EC-05 |
| TS-02 | Role → permission map equals the table of §3.7; Supplier User has none of the internal permissions | Unit | BR-01, BR-08 |
| TS-03 | Every OpenAPI operation declares `x-permissions` and the router enforces the same set | Contract | BR-08 |
| TS-04 | Sign-in callback against the test OpenID provider: account found by subject, by Global ID, created; e-mail change; reused e-mail with another Global ID | Integration | BR-05, EC-06, EC-07 |
| TS-05 | Deactivated membership, suspended company, changed role during an open session | Integration | BR-07, EC-08, EC-09 |
| TS-06 | Platform Admin: sign-in, `getSession` without a company, `403` on company operations, session ends when the group is removed | Integration | BR-02, EC-10, EC-11 |
| TS-07 | Row-level security: membership policy at sign-in; `user_account` of another company invisible; audit entries cannot be updated or deleted by `saps_app` | Integration | BR-09, BR-10 |
| TS-08 | Migration on a database with the SAPS-55 data: memberships, approval routes and history kept; sessions revoked | Integration | BR-11 |
| TS-09 | Web App: menus and buttons follow `permissions`; new sign-in messages | Unit (Web App) | BR-08 |
| TS-10 | Compose smoke: demo users of the three companies and the demo Platform Admin sign in; company isolation as in SAPS-44 TS-09 | E2E | BR-01 – BR-07 |

## 6. Decisions
| Decision | Rationale | ADR |
|---|---|---|
| Memberships and permissions in the SAPS Database; Platform Admin from a Keycloak group | See ADR | [ADR-0017](../02-architecture/adr/0017-authorize-users-with-platform-managed-managers.md) |
| Invitation as its own row next to an Invited membership | The membership is the grant; the invitation holds the e-mail, the expiry and later the supplier token | — |
| Every account counts as an employee until SAPS-56 sets `EMPLOYEE_IDP_ALIAS` | Lets SAPS-57 ship before the broker; no supplier accounts exist yet | — |
| All open sessions are revoked by the migration | The session gains the membership; re-sign-in is simpler than converting sessions | — |
| `getSession` returns the permissions | The Web App shows menus by permission and needs no copy of the role map | — |

## 7. Open Questions
| # | Question | Asked to | Due | Status |
|---|---|---|---|---|
| Q1 | May a Platform Admin account also hold a membership (for example a group IT person who also works in accounting)? Proposal: no; one person uses two accounts. With both, the Platform Admin role wins and the membership is ignored. | Solution Architect / Tech Lead | before implementation | answered: no, two accounts → BR-02 |
| Q2 | Order of the issues: SAPS-57 → SAPS-58 → SAPS-56? Proposal: yes; SAPS-56 then only sets `EMPLOYEE_IDP_ALIAS` and moves the demo employees to realm `group-idp`. | Solution Architect / Tech Lead | before implementation | answered: yes ([MTG-20270301-17](../01-requirements/meetings/2027-03-01-identity-and-access.md) D10) |
| Q3 | Invitation validity (`INVITATION_VALIDITY_DAYS`) — [MTG-20270301-17](../01-requirements/meetings/2027-03-01-identity-and-access.md) Q6 | Product Owner (Customer) | before SAPS-58 | answered: 7 days → §3.8 |

## 8. Documentation Checklist
- [ ] API spec 0.15.0 (`x-permissions`, `getSession`, sign-in reasons)
- [ ] Data model (Tenant, UserAccount, Membership, Invitation, AccessAuditEvent, UserSession)
- [ ] SAPS-44 spec: BR-02, BR-05 (role and group part) and BR-08 superseded by SAPS-57 (note)
- [ ] Developer Guide: settings of §3.8, demo Platform Admin
- [ ] Glossary elements (Keycloak row) and C4 L1/L2 (Platform Admin person) — with the implementation
- [ ] arc42 §1: use case for platform administration
- [ ] Release notes entry prepared
