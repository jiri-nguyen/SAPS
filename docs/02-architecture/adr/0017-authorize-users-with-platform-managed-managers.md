---
id: ADR-0017
title: "ADR-0017: Authorize users in the SAPS Database; the Platform Admin manages companies and Accounting Managers"
status: accepted         # proposed | accepted | rejected | deprecated | superseded
date: 2027-03-01         # date of the latest status change
owner: "Solution Architect (our company)"
deciders: ["Product Owner (Customer)", "Solution Architect (our company)"]
consulted: []
last_updated: 2027-03-01
supersedes: "ADR-0015"
superseded_by: ""
related: [MTG-20270301-17, DEC-061, DEC-083, DEC-085, DEC-086, DEC-087, NFR-SEC-001, NFR-SEC-002, NFR-MAINT-001, ADR-0009, ADR-0010, ADR-0011, ADR-0015, ADR-0016, SAPS-57, SAPS-58]
---

# ADR-0017: Authorize users in the SAPS Database; the Platform Admin manages companies and Accounting Managers

## Context and Problem Statement
[ADR-0015](0015-authorize-users-in-the-saps-database.md) moved authorization from Keycloak groups and realm roles into the
SAPS Database: Keycloak authenticates; memberships, roles and vendor scopes live next to the business data; the Platform
Admin is granted in Keycloak. It assumed that an Accounting Manager manages all members of the company, including other
Accounting Managers, and therefore asked for notifications when an Accounting Manager grants the Manager role.

The Product Owner changed who administers access ([DEC-087](../../01-requirements/decision-log.md#dec-087),
[MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md) D8, D9):
- Only a **Platform Admin** grants, removes and deactivates the Accounting Manager role, and switches a company to Active.
- The **Accounting Manager** manages Accounting Members only.
- The Accounting Manager is not a superset of the Accounting Member (no upload, no exception handling), as in the PoC.
- A Platform Admin account holds no membership.
- A company has exactly one e-mail domain ([DEC-061](../../01-requirements/decision-log.md#dec-061)).

The other requirements of ADR-0015 stay: four roles, one company per employee, supplier contacts with several companies and
a vendor scope (after Phase 2, [DEC-086](../../01-requirements/decision-log.md#dec-086)), sign-in through the Group
Authenticator brokered by Keycloak ([ADR-0016](0016-broker-the-group-authenticator-and-host-supplier-accounts.md)).

**Question:** Where are companies, memberships and roles kept and checked, who may change them, and how does the SAPS API
decide what a request may do?

## Decision Drivers
- Platform Admins manage companies and Accounting Managers; Accounting Managers manage Accounting Members, in the SAPS Web App — [DEC-083](../../01-requirements/decision-log.md#dec-083), [DEC-087](../../01-requirements/decision-log.md#dec-087)
- No user can raise its own rights or give the Manager role inside a company
- Access rules depend on business data: the last Accounting Manager, the only approver of a level ([SAPS-55](../../03-features/SAPS-55-approval-routes.md)), claimed invoices
- Scope by company for employees and by company **and** vendor for supplier contacts — [ADR-0009](0009-isolate-tenant-data-in-a-shared-database.md), [DEC-086](../../01-requirements/decision-log.md#dec-086)
- A removed member or role loses access at the next request — [NFR-SEC-001](../../01-requirements/nfr.md#nfr-sec-001)
- Every access change is audited — [NFR-SEC-002](../../01-requirements/nfr.md#nfr-sec-002)
- Least privilege: the Platform Admin sees no invoice data; a flaw in the application must not create a Platform Admin
- Keep the identity provider replaceable without code changes — [NFR-MAINT-001](../../01-requirements/nfr.md#nfr-maint-001)

## Considered Options
1. **Keycloak groups and roles**: company and vendor groups, realm roles; the SAPS Web App changes them through the Keycloak Admin API
2. **Keycloak Authorization Services**: resources, policies and permissions evaluated by Keycloak at each request
3. **SAPS Database**: Keycloak authenticates; memberships and roles in the SAPS Database; permissions mapped from roles in code; Platform Admin granted in Keycloak
4. **External policy engine** (for example OpenFGA, Cerbos, Open Policy Agent)

## Decision Outcome
**Chosen option:** "SAPS Database", as in ADR-0015, because access is managed in the product and its rules depend on
business data in the same database; it gives immediate revocation, one transaction for access and business changes, and
row-level security for the company and the vendor scope, without administrator rights for the SAPS API in Keycloak. This
ADR restates the rules with the administration model of DEC-087.

Rules:
- **Authentication** stays in Keycloak and the SAPS API as in [ADR-0011](0011-sign-in-through-keycloak-with-a-server-side-session.md)
  (backend for frontend, session cookie). The token proves who the user is: issuer and subject, Global ID, e-mail, name,
  and the alias of the identity provider used ([ADR-0016](0016-broker-the-group-authenticator-and-host-supplier-accounts.md)).
- **Platform Admin** is the only role granted in Keycloak: membership in the group `/platform-admins`, assigned by group IT.
  Claim names are configuration. A Platform Admin account holds no membership; its memberships and invitations are ignored.
  It works only through `/v1/platform/...` operations and reads no invoice data.
- **Memberships** in the SAPS Database give the other roles: one row per user and company with role `ACCOUNTING_MANAGER`,
  `ACCOUNTING_MEMBER` or `SUPPLIER_USER`, a vendor code for supplier users, and a status (`INVITED`, `ACTIVE`, `DEACTIVATED`).
  - An employee has at most one active membership; a supplier user may have one per company.
  - Employee memberships require the employee identity provider and the company's e-mail domain; supplier memberships
    require the local supplier accounts and an e-mail domain that is **not** the domain of a group company.
- **Who changes access** (each change is a separate permission, never inferred from a role name in the code):
  | Change | Who |
  |---|---|
  | Register, change, suspend, reactivate a company; go-live | Platform Admin |
  | Invite, promote to, demote from, deactivate the Accounting Manager role | Platform Admin |
  | Invite and deactivate Accounting Members | Accounting Manager of the company |
  | Invite and revoke supplier contacts (after Phase 2) | Accounting Manager of the company |
  An Accounting Manager can never change an Accounting Manager membership, including its own.
- **Invitations** are matched at the first sign-in by the verified e-mail address; the Global ID (employees) or the
  Keycloak subject (suppliers) is then bound to the user account, and later sign-ins match that, not the e-mail address.
- **Session:** the session stores the active membership (or the Platform Admin flag). Every request re-reads the
  membership and the company status, so a deactivation, a role change or a suspended company applies at the next request.
- **Permissions:** each role maps to a fixed set of permissions in domain code (no custom roles). Each operation declares
  `x-permissions` in the OpenAPI specification; the SAPS API checks them with one dependency. Resource rules stay in the
  application services (approver of the current level, owner of a claim). The permission set is specified in
  [SAPS-57](../../03-features/SAPS-57-authorization-and-memberships.md) §3.7 and changes through that spec, not through an ADR.
- **Row-level security** ([ADR-0009](0009-isolate-tenant-data-in-a-shared-database.md)) gets a second dimension for supplier
  users: each transaction sets the company and a scope (`tenant`, or `vendor` with the vendor code); tables with a vendor add
  a policy on it; without the settings no row is visible. Supplier users get their own operations and response schemas.
- The **membership** and **user account** tables can be read at sign-in, before the company is known, only through a narrow
  policy on the user's own rows.
- **Platform operations** set the target company for each transaction and never read invoice data.
- **Audit:** every change of a company, membership, invitation or role is written to an append-only access audit log
  ([NFR-SEC-002](../../01-requirements/nfr.md#nfr-sec-002)).
- **Safeguards:** the last active Accounting Manager of a company cannot be demoted or deactivated; a member who is the only
  approver of a level cannot be deactivated until the route changes; claims of a deactivated member are released.

### Consequences
- **Good:** Rights inside a company cannot be raised from inside the company: the Manager role always comes from a Platform Admin.
- **Good:** Removed access applies at the next request; access checks and business rules share one transaction.
- **Good:** The identity provider can change without moving access data; the SAPS API needs no Keycloak administrator rights.
- **Good:** The permission set lives in a feature spec and can evolve without superseding this ADR.
- **Bad:** Every change of an Accounting Manager, and every go-live, needs a Platform Admin (group IT); companies depend on
  their response time.
- **Bad:** Access is in two places: the Platform Admin in Keycloak, all other roles in SAPS; access reviews look at both.
- **Bad:** The SAPS team builds and maintains platform screens, member management, invitations and the audit log.
- **Neutral:** Supersedes ADR-0015 (no notifications for Manager grants; the Accounting Manager manages Accounting Members
  only; one e-mail domain per company, so no domain table). ADR-0010 stays superseded.

### Confirmation
- Integration tests: a deactivated member gets `401` at the next request; a member of company A cannot read company B; an
  Accounting Manager cannot change an Accounting Manager membership; a Platform Admin cannot read invoices; the last
  Accounting Manager cannot be removed.
- A test checks that every OpenAPI operation declares `x-permissions` and that the SAPS API enforces exactly these.
- Revisit if fine-grained rules grow (for example access per cost center or delegation): then evaluate a policy engine.

## Pros and Cons of the Options

### Keycloak groups and roles
- Good, because group IT manages all access in one place, and tokens carry the access.
- Bad, because Accounting Managers managing Accounting Members would need realm user administration rights for the SAPS API.
- Bad, because company and vendor scopes multiply the groups; rules across access and business data span two systems.
- Bad, because a removed role stays valid until the access token expires.

### Keycloak Authorization Services
- Good, because policies are central and standard (UMA).
- Bad, because it ties the SAPS API to Keycloak-specific APIs, adds a call per request and does not cover row-level security.

### SAPS Database
- Good, because access lives next to the data it protects, under row-level security, and changes apply at once.
- Bad, because the team builds the administration screens and the audit.

### External policy engine
- Good, because relationship-based rules scale to complex sharing models.
- Bad, because four fixed roles and two scopes do not need it; it adds a container and a new skill.

## More Information
- Customer agreement: [DEC-085](../../01-requirements/decision-log.md#dec-085), [DEC-087](../../01-requirements/decision-log.md#dec-087)
  ([MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md) D4, D8, D9).
- The detailed comparison of the options is in [ADR-0015](0015-authorize-users-in-the-saps-database.md); the drivers did not change it.
