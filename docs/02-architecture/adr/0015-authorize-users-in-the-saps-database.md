---
id: ADR-0015
title: "ADR-0015: Authorize users in the SAPS Database with memberships and permissions; authenticate in Keycloak"
status: superseded         # proposed | accepted | rejected | deprecated | superseded
date: 2027-03-01         # date of the latest status change
owner: "Solution Architect (our company)"
deciders: ["Product Owner (Customer)", "Solution Architect (our company)"]
consulted: []
last_updated: 2027-03-01
supersedes: "ADR-0010"
superseded_by: "ADR-0017"
related: [MTG-20270301-17, DEC-054, DEC-056, DEC-059, DEC-083, DEC-085, DEC-086, NFR-SEC-001, NFR-MAINT-001, ADR-0009, ADR-0010, ADR-0011, ADR-0016, SAPS-57, SAPS-58]
---

# ADR-0015: Authorize users in the SAPS Database with memberships and permissions; authenticate in Keycloak

## Context and Problem Statement
Today Keycloak decides both who a user is and what the user may do: one group per company and two realm roles; the SAPS
API accepts a token with exactly one company group, a matching e-mail domain and exactly one role
([ADR-0010](0010-use-one-keycloak-realm-with-company-groups.md), [ADR-0011](0011-sign-in-through-keycloak-with-a-server-side-session.md)).
Users and roles are managed by the team in the Keycloak admin console ([DEC-054](../../01-requirements/decision-log.md#dec-054)).

New requirements ([MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md)):
- Four roles: **Platform Admin**, **Accounting Manager**, **Accounting Member**, **Supplier User**.
- The Platform Admin registers companies and names the first Accounting Manager; the Platform Admin sees no invoice data.
- The Accounting Manager manages the members of the company in the SAPS Web App, including other Accounting Managers,
  and invites supplier contacts.
- An employee belongs to exactly one company; a supplier contact may work with several companies and switches between them.
- A supplier contact sees only the data of its own vendor in the selected company (supplier features come after Phase 2).
- Users sign in through the Group Authenticator, brokered by Keycloak ([ADR-0016](0016-broker-the-group-authenticator-and-host-supplier-accounts.md)).

**Question:** Where are companies, memberships and roles kept and checked, and how does the SAPS API decide what a request
may do?

## Decision Drivers
- Accounting Managers manage access in the SAPS Web App without the Keycloak admin console — [DEC-083](../../01-requirements/decision-log.md#dec-083)
- Access rules depend on business data: the last Accounting Manager, the only approver of a level ([SAPS-55](../../03-features/SAPS-55-approval-routes.md)), claimed invoices
- Scope by company for employees and by company **and** vendor for supplier contacts — [ADR-0009](0009-isolate-tenant-data-in-a-shared-database.md), [DEC-086](../../01-requirements/decision-log.md#dec-086)
- A removed member or role loses access at the next request
- Least privilege: the Platform Admin sees no invoice data; a flaw in the application must not create a Platform Admin
- Keep the identity provider replaceable without code changes — [NFR-MAINT-001](../../01-requirements/nfr.md#nfr-maint-001)
- Few moving parts before the demo on 2027-08-30 — [DEC-052](../../01-requirements/decision-log.md#dec-052)

## Considered Options
1. **Keycloak groups and roles** (extend ADR-0010): company and vendor groups, realm roles; the SAPS Web App changes them through the Keycloak Admin API
2. **Keycloak Authorization Services**: resources, policies and permissions evaluated by Keycloak at each request
3. **SAPS Database**: Keycloak authenticates; memberships and roles in the SAPS Database; permissions mapped from roles in code; Platform Admin granted in Keycloak
4. **External policy engine** (for example OpenFGA, Cerbos, Open Policy Agent)

## Decision Outcome
**Chosen option:** "SAPS Database", because access is managed by Accounting Managers inside the product and its rules
depend on business data in the same database; it gives immediate revocation, one transaction for access and business
changes, and row-level security for both the company and the vendor scope, without giving the SAPS API administrator
rights in Keycloak.

Rules:
- **Authentication** stays in Keycloak and the SAPS API as in [ADR-0011](0011-sign-in-through-keycloak-with-a-server-side-session.md)
  (backend for frontend, session cookie). The token proves who the user is: issuer and subject, Global ID, e-mail, name,
  and the alias of the identity provider used ([ADR-0016](0016-broker-the-group-authenticator-and-host-supplier-accounts.md)).
- **Platform Admin** is the only role granted in Keycloak: membership in the group `/platform-admins`, assigned by group IT.
  Claim names are configuration. The Platform Admin needs no membership and works only through `/v1/platform/...` operations.
- **Memberships** in the SAPS Database give the other roles: one row per user and company with role `ACCOUNTING_MANAGER`,
  `ACCOUNTING_MEMBER` or `SUPPLIER_USER`, a vendor code for supplier users, and a status (`INVITED`, `ACTIVE`, `DEACTIVATED`).
  - An employee has at most one active membership ([DEC-086](../../01-requirements/decision-log.md#dec-086)); a supplier user may have one per company.
  - Employee memberships require the employee identity provider and an e-mail domain of the company; supplier memberships
    require the local supplier accounts and an e-mail domain that is **not** a domain of a group company.
- **Invitations** are matched at the first sign-in by the verified e-mail address; the Global ID (employees) or the
  Keycloak subject (suppliers) is then bound to the user account, and later sign-ins match that, not the e-mail address.
- **Session:** the session stores the active membership. After sign-in, a user with one active membership enters it; a
  supplier user with several chooses a company (company switcher). Every request re-reads the membership status, so a
  deactivation, a role change or a suspended company applies at the next request and ends the session.
- **Permissions:** each role maps to a fixed set of permissions in domain code (no custom roles). Each operation declares
  `x-permissions` in the OpenAPI specification instead of `x-roles`; the SAPS API checks them with one dependency.
  Resource rules stay in the application services (approver of the current level, owner of a claim).
- **Row-level security** ([ADR-0009](0009-isolate-tenant-data-in-a-shared-database.md)) gets a second dimension: each
  transaction sets the company and a scope (`tenant`, or `vendor` with the vendor code). Tables with a vendor (invoices
  and their children) add a policy `scope = 'tenant' OR vendor_code = <session vendor>`; without the settings no row is
  visible. Supplier users get their own operations and response schemas (`/v1/supplier/...`) that leave out internal data.
- The **membership** table can be read at sign-in, before the company is known, only through a narrow policy on the
  user's own rows.
- **Platform operations** (companies, first Accounting Manager) run with the target company set for the transaction; they
  never read invoice data.
- **Audit:** every change of a company, membership, invitation or role is written to an access audit log
  ([NFR-SEC-002](../../01-requirements/nfr.md#nfr-sec-002)); granting the Accounting Manager role notifies the other Accounting Managers of the company and
  the Platform Admins.
- **Safeguards:** the last active Accounting Manager of a company cannot be removed or demoted; a member who is the only
  approver of a level or holds claimed invoices must be replaced first.

### Consequences
- **Good:** Accounting Managers manage access in the product; no Keycloak administrator rights for the SAPS API.
- **Good:** Removed access applies at the next request (today: up to one access-token lifetime).
- **Good:** Access checks and business rules share one transaction; company and vendor isolation are enforced by the database.
- **Good:** The identity provider (Keycloak, later another) can change without moving access data.
- **Bad:** The SAPS team builds and maintains member management screens, invitations and the audit log.
- **Bad:** Access is in two places: the Platform Admin in Keycloak, all other roles in SAPS; access reviews must look at both.
- **Bad:** An Accounting Manager can grant the Manager role alone; mitigated by the audit log and notifications.
- **Neutral:** Supersedes ADR-0010 (company groups and realm roles) and the acceptance rule "Who the user is" of
  ADR-0011; one realm stays ([ADR-0016](0016-broker-the-group-authenticator-and-host-supplier-accounts.md)).
- **Neutral:** Data model changes: `UserAccount` becomes global (Global ID, identity provider alias, user type);
  new `Membership`, `Invitation`, `TenantDomain`, `AccessAuditEvent`; `Tenant` gets a status and loses `keycloak_group`;
  `UserSession` stores the active membership ([data-model.md](../data-model.md), with SAPS-57).

### Confirmation
- Integration tests: a deactivated member gets `401` at the next request; a member of company A cannot read company B;
  a supplier user cannot read another vendor's invoices or call internal operations; a Platform Admin cannot read invoices;
  the last Accounting Manager cannot be removed.
- A test checks that every OpenAPI operation declares `x-permissions` and that the SAPS API enforces exactly these.
- Revisit if fine-grained rules grow (for example access per cost center or delegation): then evaluate a policy engine.

## Pros and Cons of the Options

### Keycloak groups and roles
- Good, because group IT manages all access in one place, and tokens carry the access.
- Bad, because the SAPS API needs realm user administration rights to let Accounting Managers manage members; a compromised SAPS API could change any user, including Platform Admins.
- Bad, because company and vendor scopes multiply the groups and enlarge the tokens.
- Bad, because rules across access and business data (last Manager, only approver) span two systems without one transaction.
- Bad, because a removed role stays valid until the access token expires.

### Keycloak Authorization Services
- Good, because policies are central and standard (UMA).
- Bad, because it ties the SAPS API to Keycloak-specific APIs and adds a call per request.
- Bad, because it does not solve delegated member management or row-level security; the team has no experience with it.

### SAPS Database
- Good, because access lives next to the data it protects, under row-level security, and changes apply at once.
- Good, because no administrator rights in Keycloak are needed.
- Bad, because the team builds the member management and audit.

### External policy engine
- Good, because relationship-based rules scale to complex sharing models.
- Bad, because four fixed roles and two scopes do not need it; it adds a container and a new skill.

## More Information
- Customer agreement: [DEC-085](../../01-requirements/decision-log.md#dec-085) ([MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md) D4).
- Initial permission set (to be detailed in the feature spec of SAPS-57; ✔¹ only when approver of the current level,
  ✔² own claims only):

| Permission | Platform Admin | Accounting Manager | Accounting Member | Supplier User |
|---|:-:|:-:|:-:|:-:|
| `tenant.manage` — register, change, suspend companies | ✔ | | | |
| `tenant.read` — own company profile | ✔ | ✔ | ✔ | |
| `member.assign-first-manager` | ✔ | | | |
| `member.manage` — invite, change role, deactivate | | ✔ | | |
| `member.read` | Managers only | ✔ | names only | |
| `supplier-access.manage` — invite and revoke supplier contacts | | ✔ | | |
| `settings.manage` — matching settings, processing calendar, approval routes | | ✔ | | |
| `calendar.read` | | ✔ | ✔ | |
| `invoice.read` — all invoices of the company | | ✔ | ✔ | |
| `invoice.upload` | | | ✔ | |
| `invoice.process` — claim, edit, resolve exceptions, reject | | | ✔ | |
| `invoice.release-hold` | | ✔ | | |
| `invoice.approve` | | ✔¹ | ✔¹ | |
| `claim.release` | | ✔ | ✔² | |
| `notification.read` | | ✔ | ✔ | |
| `supplier-invoice.read` — own vendor, limited fields (after Phase 2) | | | | ✔ |
| `supplier-question.manage` — questions to the accounting team (after Phase 2) | | | | ✔ |
| `audit.read` | platform events | company events | | |
