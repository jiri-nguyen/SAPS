---
title: "§11 Risks and Technical Debt"
status: draft            # draft | in-review | approved | deprecated
owner: "Solution Architect (our company)"
reviewers: ["Tech Lead (TBD)"]
last_updated: 2027-03-01
related: [ADR-0001, ADR-0004, ADR-0007, CON-03, CON-06, DEC-026, DEC-082, SAPS-18, SAPS-27, SAPS-34, SAPS-35, SAPS-44]
---

# §11 Risks and Technical Debt

Probability and impact are the Solution Architect's assessment; reviewed at each milestone.

## 11.1 Risks

| ID | Title | Probability | Impact | Owner | Status |
|---|---|---|---|---|---|
| [RSK-01](#rsk-01) | Real SAP / MuleSoft data differs from the dummy data model | Medium | Medium | Solution Architect | open |
| [RSK-02](#rsk-02) | The multi-tenancy model chosen after the PoC requires major changes | Medium | High | Solution Architect | open |
| [RSK-03](#rsk-03) | Mail attachments are not scanned for malware in Phase 2 | Medium | Medium | Solution Architect | open |
| [RSK-04](#rsk-04) | A leaver disabled in the Group Authenticator keeps an open SAPS session | Medium | Medium | Solution Architect | open |

### RSK-01
**Real SAP / MuleSoft data differs from the dummy data model**

| Field | Value |
|---|---|
| Description | The PoC uses dummy ERP fixtures shaped by our logical model ([data-model.md §4.2](../data-model.md#42-external-entities-read-through-ports-not-stored)). The real SAP ECC / S/4HANA data and the contracts of the MuleSoft MCP Tools and the MuleSoft posting API are unknown ([CON-03](02-constraints.md)), so the ERP Data Port and matching may need changes after the PoC. The mock MuleSoft MCP server of SAPS-48 invents tool names and schemas ([DEC-082](../../01-requirements/decision-log.md#dec-082)). |
| Probability | Medium |
| Impact | Medium — rework of adapters and matching after the PoC; schedule of the next phase |
| Mitigation | Keep ERP access behind the ERP Data Port ([ADR-0001](../adr/0001-isolate-extraction-and-erp-behind-ports.md)); keep fixtures close to standard SAP purchasing entities; request the MuleSoft MCP Tool and API specifications as early as possible; keep the mock MuleSoft MCP server thin and replace its tools when the real list arrives. |
| Contingency | Map SAP fields to the logical model inside the adapter; extend the model where needed. |
| Owner | Solution Architect |
| Status | open |
| Source | [ADR-0001](../adr/0001-isolate-extraction-and-erp-behind-ports.md), [Test Strategy §13](../../05-testing/test-strategy.md#13-risks--assumptions) |

### RSK-02
**The multi-tenancy model chosen after the PoC requires major changes**

| Field | Value |
|---|---|
| Description | The product will serve many companies on AWS ([DEC-026](../../01-requirements/decision-log.md#dec-026), [CON-06](02-constraints.md)). The PoC only adds a tenant key ([ADR-0007](../adr/0007-prepare-data-model-for-tenants.md)). A strong isolation model (database or AWS account per tenant) would change deployment, file storage layout, queues and operations. |
| Probability | Medium |
| Impact | High — effort and schedule of the first phase after the PoC |
| Mitigation | Keep tenant-specific logic behind the existing ports; analyze isolation, compliance and cost requirements right after the PoC demo and record them in a new ADR before production design starts. |
| Contingency | Plan the first post-PoC phase with a dedicated multi-tenancy work package. |
| Owner | Solution Architect |
| Status | open |
| Source | [DEC-026](../../01-requirements/decision-log.md#dec-026), [ADR-0007](../adr/0007-prepare-data-model-for-tenants.md) |

### RSK-03
**Mail attachments are not scanned for malware in Phase 2**

| Field | Value |
|---|---|
| Description | In Phase 2 invoices arrive by e-mail from senders that are not checked ([DEC-055](../../01-requirements/decision-log.md#dec-055)); attachments are stored and shown in the SAPS Web App without a malware scan ([ADR-0012](../adr/0012-read-invoice-mailboxes-through-a-mail-port.md)). |
| Probability | Medium |
| Impact | Medium — a harmful file could reach users who open the invoice file |
| Mitigation | Accept only PDF, PNG and JPG; check the type by content (magic bytes) and the size, as for uploads; never execute files; serve files with their checked content type; plan a malware scan when moving to AWS. |
| Contingency | Disable the mailbox intake of a company and remove the affected files. |
| Owner | Solution Architect |
| Status | open |
| Source | [ADR-0012](../adr/0012-read-invoice-mailboxes-through-a-mail-port.md) |

### RSK-04
**A leaver disabled in the Group Authenticator keeps an open SAPS session**

| Field | Value |
|---|---|
| Description | Keycloak brokers the Group Authenticator ([ADR-0016](../adr/0016-broker-the-group-authenticator-and-host-supplier-accounts.md)). A refresh at Keycloak does not ask the Group Authenticator again, so a user disabled there keeps the Keycloak and SAPS sessions until they time out. Whether the Group Authenticator supports back-channel logout or SAML single logout is not known ([MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md) Q1). |
| Probability | Medium |
| Impact | Medium — a leaver can still read and change invoice data of the company until the session ends |
| Mitigation | Use back-channel logout or single logout if the Group Authenticator supports it; otherwise limit the Keycloak session of brokered users to the SAPS absolute session timeout; the Accounting Manager deactivates the membership, which ends the SAPS sessions at the next request ([ADR-0017](../adr/0017-authorize-users-with-platform-managed-managers.md)). |
| Contingency | A Platform Admin ends the user's sessions in Keycloak (back-channel logout to the SAPS API). |
| Owner | Solution Architect |
| Status | open |
| Source | [MTG-20270301-17](../../01-requirements/meetings/2027-03-01-identity-and-access.md) R9 |

## 11.2 Technical Debt

| ID | Title | Impact | Remediation effort | Status |
|---|---|---|---|---|
| [TD-01](#td-01) | Worker holds a database transaction for the whole job | M | M | open |
| [TD-02](#td-02) | No tenant isolation in the PoC | H | L | resolved |
| [TD-03](#td-03) | No account lockout or sign-in rate limiting | M | S | resolved |
| [TD-04](#td-04) | No EX1 after the last retry of `process_invoice` | M | S | resolved |
| [TD-05](#td-05) | Dates of the demo fixtures age | M | S | open |


### TD-01
**Worker holds a database transaction for the whole job**

| Field | Value |
|---|---|
| Description | A SAPS Worker actor locks the invoice row and keeps one transaction open from start to end of the job. The lock also tells the sweeper that the job is running (`FOR UPDATE SKIP LOCKED`). |
| Cause | Simplest correct design for the PoC, where extraction and ERP data are dummy and a job takes milliseconds ([ADR-0004](../adr/0004-process-invoices-in-background-worker.md), spike [SAPS-34](https://linear.app/jiringuyen/issue/SAPS-34)). |
| Impact | With real OCR / AI and SAP calls (seconds or longer), long transactions hold database connections and locks, which limits throughput ([NFR-SCAL-001](../../01-requirements/nfr.md#nfr-scal-001)). |
| Remediation | Replace the long transaction with a lease: set status Matching with a `processing_until` timestamp in a short transaction, call external services outside any transaction, save the result in a second short transaction; the sweeper re-sends invoices whose lease has expired. |
| Effort | M |
| Backlog | TBD — before real extraction or SAP integration starts |
| Status | open |

### TD-02
**No tenant isolation in the PoC**

| Field | Value |
|---|---|
| Description | All tenant-owned tables carry `tenant_id` and queries filter by the signed-in user's tenant, but there is no enforced isolation (no row-level security, no per-tenant schema, database or storage layout) and it is not tested as a security boundary. |
| Cause | The PoC serves one company; the multi-tenancy model is analyzed after the PoC ([ADR-0007](../adr/0007-prepare-data-model-for-tenants.md)). |
| Impact | The system must not hold data of a second company until isolation is designed and tested. |
| Remediation | Post-PoC multi-tenancy ADR; implement and test the chosen isolation model before onboarding a second tenant. |
| Effort | L |
| Backlog | [SAPS-41](https://linear.app/jiringuyen/issue/SAPS-41) |
| Status | resolved — [SAPS-41](../../03-features/SAPS-41-tenant-isolation.md): row-level security on every tenant-owned table ([ADR-0009](../adr/0009-isolate-tenant-data-in-a-shared-database.md)) |

### TD-03
**No account lockout or sign-in rate limiting**

| Field | Value |
|---|---|
| Description | `createSession` does not lock accounts or slow down repeated failed sign-ins. |
| Cause | PoC runs locally with seeded, synthetic demo users ([SAPS-27](../../03-features/SAPS-27-user-roles-sign-in.md) Q3). |
| Impact | Password guessing is not limited; acceptable only without real users or network exposure. |
| Remediation | Rate limiting per username and per IP, temporary lockout after repeated failures, or SSO through an identity provider (replaces ADR-0008). |
| Effort | S |
| Backlog | [SAPS-43](https://linear.app/jiringuyen/issue/SAPS-43) |
| Status | resolved — [SAPS-44](../../03-features/SAPS-44-single-sign-on.md): sign-in only through Keycloak, whose brute-force protection locks an account for a while after repeated failures (realm of SAPS-43); `createSession` is removed |

### TD-04
**No EX1 after the last retry of `process_invoice`**

| Field | Value |
|---|---|
| Description | When `process_invoice` fails on every Dramatiq retry, the invoice stays Uploaded; ADR-0004 S4 says extraction failures after the last retry set it to Exception (EX1). |
| Cause | The Dummy Extraction Adapter cannot fail (lookup in a loaded sample set); only infrastructure errors can, and the sweeper ([SAPS-37](https://linear.app/jiringuyen/issue/SAPS-37)) re-sends the message ([SAPS-18](../../03-features/SAPS-18-dummy-invoice-extraction.md), agreed 2026-12-15). |
| Impact | With a real extraction service, a file it can never read would be retried by the sweeper forever and never reach the exception queue. |
| Remediation | Dramatiq middleware on the final failure of `process_invoice`: in a new transaction, raise EX1 with the error reason, set Exception and notify Accounting Members; limit sweeper re-sends per invoice. |
| Effort | S |
| Backlog | [SAPS-38](https://linear.app/jiringuyen/issue/SAPS-38) |
| Status | resolved — [SAPS-38](../../03-features/SAPS-38-ex1-after-last-retry.md): the callback `process_invoice_failed` raises EX1 after the last retry; the sweeper stops after `SWEEPER_MAX_RESENDS` re-sends |

### TD-05
**Dates of the demo fixtures age**

| Field | Value |
|---|---|
| Description | The delayed invoice check (EX15) compares the invoice date with the real today. The non-trade demo samples are dated 2027-08-02 so that they are not delayed on the demo day; from 2027-11-02 they would be. |
| Cause | Fixtures instead of a date setting ([SAPS-54](../../03-features/SAPS-54-non-trade-po-checks.md) Q1). |
| Impact | After 2027-11-02 the CI smoke test and a later demo fail on EX15 for samples that should pass. |
| Remediation | Before a demo after that date, move the dates of the non-trade samples (and their PO dates) closer to it and regenerate the sample set; the unit test `test_non_trade_samples_are_neither_late_nor_delayed_on_the_demo_day` names the samples. |
| Effort | S |
| Backlog | — |
| Status | open |
