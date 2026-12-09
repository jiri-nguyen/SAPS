---
id: ADR-0016
title: "ADR-0016: Broker the Group Authenticator through Keycloak and host supplier accounts in the same realm"
status: accepted         # proposed | accepted | rejected | deprecated | superseded
date: 2027-03-01         # date of the latest status change
owner: "Solution Architect (our company)"
deciders: ["Product Owner (Customer)", "Solution Architect (our company)"]
consulted: []
last_updated: 2027-03-01
supersedes: ""
superseded_by: ""
related: [MTG-20270301-17, DEC-049, DEC-053, DEC-061, DEC-084, DEC-086, NFR-SEC-001, NFR-MAINT-001, ADR-0010, ADR-0011, ADR-0015, SAPS-56]
---

# ADR-0016: Broker the Group Authenticator through Keycloak and host supplier accounts in the same realm

## Context and Problem Statement
Keycloak is the identity broker of Smart-AP-Suite ([DEC-049](../../01-requirements/decision-log.md#dec-049)); the SAPS
API signs users in through it and keeps a server-side session ([ADR-0011](0011-sign-in-through-keycloak-with-a-server-side-session.md)).
[ADR-0010](0010-use-one-keycloak-realm-with-company-groups.md) assumed Microsoft Entra ID as the group's identity provider.

New information ([MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md)):
- The group has its own authenticator (the **Group Authenticator**), not Entra ID. Users sign in there with a Global ID
  and password or with an e-mail address and password. It supports OpenID Connect and SAML 2.0.
- It returns e-mail address, Global ID and name. The Global ID never changes. Back-channel logout support is not known.
- Supplier contacts must sign in too (after Phase 2). They have no account in the Group Authenticator.
- Who may do what is decided in the SAPS Database ([ADR-0015](0015-authorize-users-in-the-saps-database.md)); the
  identity provider only proves who the user is.
- The Phase 2 demo runs locally ([DEC-053](../../01-requirements/decision-log.md#dec-053)) and shows a simulated Group
  Authenticator with both protocols.

**Question:** How does Keycloak connect the Group Authenticator, where do supplier accounts live, and which identity
facts does the SAPS API rely on?

## Decision Drivers
- Employees sign in with the Group Authenticator; SAPS never sees their passwords — [NFR-SEC-001](../../01-requirements/nfr.md#nfr-sec-001)
- OpenID Connect or SAML, chosen by need, without SAPS code changes — [NFR-MAINT-001](../../01-requirements/nfr.md#nfr-maint-001)
- A stable key for each person: the Global ID, not the e-mail address
- Supplier contacts sign in without a group account, with strong authentication, and can never pass as employees
- One SAPS API client and one issuer, as today — [ADR-0011](0011-sign-in-through-keycloak-with-a-server-side-session.md)
- Few moving parts before the demo — [DEC-052](../../01-requirements/decision-log.md#dec-052)

## Considered Options
1. **One realm**: the Group Authenticator as an identity provider of realm `saps`; supplier contacts as local Keycloak accounts in the same realm
2. **Two realms**: realm `saps` for employees, realm `saps-suppliers` for supplier contacts
3. **No local accounts**: supplier contacts sign in with their own company's identity provider or with e-mail one-time codes

## Decision Outcome
**Chosen option:** "One realm", because it keeps one issuer and one client for the SAPS API, and the realm's password
and multi-factor settings then apply only to supplier contacts, since employees have no Keycloak password.

Rules:
- **Group Authenticator connection:** an identity provider with alias `group` in realm `saps`.
  - **OpenID Connect** is preferred: discovery URL, confidential client, Authorization Code flow; Keycloak validates the
    signature, issuer, audience and `nonce`.
  - **SAML 2.0** when group IT requires it: exchanged metadata, signed assertions (encrypted when the Group Authenticator
    supports it), NameID format **persistent** carrying the Global ID; certificate rollover planned with group IT.
  - Mappers import the Global ID into the user attribute `global_id`, and e-mail and name from the protocol's claims or
    attributes; sync mode "force" keeps e-mail and name current at each sign-in.
  - First broker login: the Keycloak user is created automatically, without a profile review page. Keycloak never links a
    brokered sign-in to an existing local account by e-mail.
  - "Trust e-mail" is on only if the Group Authenticator verifies e-mail addresses (MTG-20270301-17 Q2).
- **Supplier accounts:** local Keycloak accounts, created only by invitation (self-registration off). Required: verified
  e-mail, a password policy, one-time password or WebAuthn as a second factor, brute-force detection, reset by e-mail.
  E-mail addresses in a domain of a group company are refused for supplier accounts. Creating the account and sending the
  set-up e-mail is done by the SAPS API through an identity administration port (an adapter for the Keycloak Admin API with
  a service account limited to creating users); this comes with the supplier portal.
- **Tokens to the SAPS API** (one client, as in ADR-0011) carry: `sub`, `email`, `email_verified`, `name`, `global_id`
  (employees), the identity provider alias (`group` or none for local accounts), and the Platform Admin group. The SAPS API
  treats a user as an employee only when the alias is `group`.
- **Sign-in page of the SAPS Web App:** two entries. "Employee" starts the sign-in with `kc_idp_hint=group`, so the user
  goes straight to the Group Authenticator. "Supplier" shows the Keycloak sign-in form of the local accounts.
- **Logout:** SAPS sign-out ends the Keycloak session (ADR-0011). If the Group Authenticator supports back-channel logout
  or SAML single logout, Keycloak accepts it and forwards it to the SAPS API's back-channel logout. If not, the Keycloak
  session of brokered users is limited to the SAPS absolute session timeout, and deactivation in SAPS stays the fast path
  ([RSK-04](../arc42/11-risks-and-technical-debt.md#rsk-04)).
- **Demo (Phase 2):** a second realm `group-idp` in the same Keycloak container simulates the Group Authenticator: the
  username is the Global ID, sign-in with username or e-mail, attributes `global_id`, `email`, `name`. Realm `saps` connects
  to it twice, once with OpenID Connect and once with SAML; the active one is chosen by configuration. Both realm exports
  are kept in the repository.

### Consequences
- **Good:** OpenID Connect or SAML is a Keycloak configuration; the SAPS API is unchanged.
- **Good:** One issuer, one client, one session model for employees and suppliers.
- **Good:** Supplier contacts cannot pass as employees: employee status needs the `group` alias and a company domain.
- **Bad:** Supplier accounts share realm settings (theme, session lengths) with employees; acceptable because employees
  have no Keycloak password and the theme is the product's.
- **Bad:** The SAPS API needs a Keycloak administration adapter for supplier invitations (after Phase 2).
- **Bad:** Without back-channel logout, a leaver keeps a SAPS session until it times out or is deactivated in SAPS.
- **Neutral:** Replaces the "Entra ID later" part of [ADR-0010](0010-use-one-keycloak-realm-with-company-groups.md); its
  company groups and realm roles are replaced by [ADR-0015](0015-authorize-users-in-the-saps-database.md).

### Confirmation
- Demo and CI: sign-in through the simulated Group Authenticator with OpenID Connect and with SAML gives the same SAPS
  user (same `global_id`).
- Integration test: a local account with a group-company e-mail domain is refused as an employee.
- The realm exports are reviewed against these rules before the demo and before the connection to the real Group Authenticator.

## Pros and Cons of the Options

### One realm
- Good, because the SAPS API keeps one issuer, one client and one sign-in flow.
- Good, because realm password and second-factor settings affect only supplier accounts.
- Bad, because supplier and employee sign-in share realm-wide settings.

### Two realms
- Good, because supplier accounts are fully separated (settings, administrators).
- Bad, because the SAPS API must handle two issuers and two clients, and the sign-in page must know the user type first.
- Bad, because two realm configurations must be kept aligned.

### No local accounts
- Good, because no supplier passwords are kept.
- Bad, because most suppliers have no identity provider that the group can trust; one per supplier is heavy to manage.
- Bad, because e-mail one-time codes alone are weaker than password plus second factor for access to financial data.

## More Information
- Customer agreement: [DEC-084](../../01-requirements/decision-log.md#dec-084) and [DEC-086](../../01-requirements/decision-log.md#dec-086) ([MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md) D1, D5 – D7).
- Revisit if large suppliers ask to sign in with their own identity provider: Keycloak can add it as another identity
  provider (or use Keycloak Organizations per supplier) without SAPS code changes.
