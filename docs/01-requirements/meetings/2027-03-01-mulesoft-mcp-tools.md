---
id: MTG-20270301-16
title: "MTG-20270301-16 — MuleSoft MCP Tools and APIs for the ERP integration"
status: draft            # draft | in-review | approved
owner: "Solution Architect (our company)"
reviewers: ["Solution Architect (our company)"]
last_updated: 2027-03-01
related: [SAPS-48, SCP-IN-15, SCP-IN-17, CON-03, RSK-01, DEC-004, DEC-048, DEC-056, DEC-063, DEC-064, ADR-0001, ADR-0013, DEC-080, DEC-081, DEC-082, SCP-OUT-16]
---

# MTG-20270301-16 — MuleSoft MCP Tools and APIs for the ERP integration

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
| [MTG-20270301](2027-03-01-phase-2-kickoff.md) #Q7 | Priority of ERP integration; is MuleSoft / SAP access available in this phase? | Partly answered: MuleSoft and the ERP are still not available; SAPS-48 starts with a mock MCP server (D3). Priority still open. |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q4 | Kickoff Q8 – Q12: NFR targets, peaks, retention, load test, UI language | Still open |
| [MTG-20270301-2](2027-03-01-phase-2-requirements.md) #Q1 | Go-live date and budget | Still open |
| [MTG-20270301-3](2027-03-01-tenancy-and-identity.md) #Q1 | Data residency per country | Still open |
| [MTG-20270301-9](2027-03-01-po-invoice-posting-and-matching.md) #A4 | Demo scenario catalog (SAPS-47) | On hold |
| [MTG-20270301-15](2027-03-01-approval-routes.md) #A3, #A4 | Linear issue and feature spec for SAPS-55 | Done: spec approved and implemented |
| [MTG-20270301-15](2027-03-01-approval-routes.md) #Q18 | Priority of SCP-IN-24 and whether it is part of the Phase 2 demo | Still open |

## 4. Agenda
1. MuleSoft MCP Tools or MuleSoft APIs per ERP operation
2. An AI agent that calls the tools on a local machine
3. Start of SAPS-48

## 5. Discussion
### 5.1 MuleSoft MCP Tools or MuleSoft APIs per ERP operation
- Today the documents say "MuleSoft APIs **or** MuleSoft MCP Tools" without an order
  ([DEC-004](../decision-log.md#dec-004), [CON-03](../../02-architecture/arc42/02-constraints.md), [SCP-IN-15](../scope.md)).
- The Product Owner: **MuleSoft MCP Tools are preferred**. An operation of the business flow that should not use an MCP
  Tool may use a MuleSoft API. The Solution Architect is asked to say which operations should and should not use MCP Tools.
- The Solution Architect noted: using MCP Tools does not require an AI agent. MCP is a protocol; the Background Worker
  calls a tool as a plain client, with no LLM in between, so matching and posting stay deterministic and auditable.
- The ERP operations of the business flow today (ERP Data Port and ERP Posting Port,
  [ADR-0001](../../02-architecture/adr/0001-isolate-extraction-and-erp-behind-ports.md),
  [ADR-0013](../../02-architecture/adr/0013-post-invoices-through-an-erp-posting-port.md)) and the proposal of the Solution
  Architect:

  | Operation | Used by | Channel | Reason |
  |---|---|---|---|
  | Read purchase orders | Matching (Background Worker) | MCP Tool | Read only, safe to repeat |
  | Read goods receipt lines (DO numbers) | Matching of trade PO invoices | MCP Tool | Read only, safe to repeat |
  | Read purchasing info records (PIR prices) | Matching | MCP Tool | Read only, safe to repeat |
  | Read accounting values (GL accounts, cost centers) | Non-PO review (a user waits) | MCP Tool, cached per company | Read only; the lists change rarely |
  | Post an invoice | Posting (Background Worker) | MuleSoft API | Writes to the ledger; needs exactly once |

- Why posting uses the MuleSoft API:
  - **Exactly once:** ADR-0013 needs the ERP side to return the same document number for the same idempotency key. An API
    has an explicit contract for this (key header, status codes that separate "retry" from "rejected"). An MCP Tool
    reports a business error as text in a result flagged `isError`, and an output schema is optional, so "rejected",
    "timed out, maybe posted" and "network error" are hard to tell apart.
  - **Governance:** an MCP server is often shared with AI agents. A tool that writes accounting documents is a risk on
    the customer side.
  - **Audit:** a versioned API contract supports the "Posting failed" exception planned with the MuleSoft adapter
    ([DEC-064](../decision-log.md#dec-064)).
- The Solution Architect asked whether the MCP Tools declare an **output schema** and return structured content; a tool
  that returns only free text for an LLM to read is not fit for matching. The Product Owner confirmed: every MuleSoft
  MCP Tool has an output schema.
- The Product Owner agreed with the proposal (D1). Because the channel of each operation is now fixed, there is **no
  fallback** between MCP Tools and APIs: each operation has one channel, and the channel is not a setting.

### 5.2 An AI agent that calls the tools on a local machine
- The Product Owner asked whether an AI agent can call the tools on a local machine.
- The Solution Architect explained the options: a coding assistant connected to the MCP server, a small agent on a cloud
  LLM API, or an LLM running locally with Ollama. The Solution Architect also listed possible product features (explain an
  exception, suggest a GL account and cost center, free questions about POs).
- The Product Owner decided (D2):
  - only an **LLM running locally with Ollama** calls the tools;
  - this is a tool for development and demos, **not a product feature**; the product features listed above are not wanted.
- The Solution Architect noted: the agent uses the read tools only, so it cannot change ERP data. With a local LLM no ERP
  data leaves the machine.

### 5.3 Start of SAPS-48
- MuleSoft and the ERP are still not available ([DEC-064](../decision-log.md#dec-064)).
- The Product Owner asked to build a **mock MuleSoft MCP server now**, as part of
  [SAPS-48](https://linear.app/jiringuyen/issue/SAPS-48) (D3).
- The Solution Architect noted:
  - The mock server serves the read tools from the same data as the Dummy ERP Adapter, so the demo samples (DS-xx) keep
    their results.
  - Tool names and schemas are invented until the MuleSoft team delivers the real ones. ADR-0001 rejected mock services
    for this reason ("we must invent a contract that the real MuleSoft APIs will probably not match"). The mock server
    must therefore stay thin and be replaced as soon as the real tool list exists (Q1). A new ADR records this (§7.2).

## 6. Decisions
Proposed by the Solution Architect; D1 – D3 stated or confirmed by the Product Owner; logged in the decision log.

| # | Decision | Decided by | Logged as |
|---|---|---|---|
| D1 | The system reads ERP data (purchase orders, goods receipts, purchasing info records, accounting values) through **MuleSoft MCP Tools**; every tool has an output schema. It posts invoices through the **MuleSoft API**. Each operation has one fixed channel; there is no fallback between MCP Tools and APIs. Refines DEC-004 and DEC-048. | Product Owner (Customer) | [DEC-080](../decision-log.md#dec-080) |
| D2 | On a local machine, an AI agent with an **LLM running locally with Ollama** may call the read MCP Tools, for development and demos only. AI agent features in the product are out of scope. | Product Owner (Customer) | [DEC-081](../decision-log.md#dec-081); [SCP-OUT-16](../scope.md) |
| D3 | SAPS-48 starts now with a **mock MuleSoft MCP server** that serves the read tools from the dummy ERP data, and a mock MuleSoft posting API. | Product Owner (Customer) | [DEC-082](../decision-log.md#dec-082) |

## 7. Requirements Captured
| # | Information / requirement | Type | Proposed target | Status |
|---|---|---|---|---|
| R1 | MuleSoft MCP Tools are preferred; an operation that should not use an MCP Tool uses the MuleSoft API | Constraint | DEC-080; CON-03, SCP-IN-15 (wording); ADR-0014 | logged |
| R2 | Read operations through MCP Tools, posting through the MuleSoft API; one fixed channel per operation, no fallback | Functional | DEC-080; ADR-0014; SAPS-48 | logged |
| R7 | Every MuleSoft MCP Tool has an output schema | Assumption | DEC-080; ADR-0014 | logged |
| R3 | A local AI agent uses an LLM running locally with Ollama only; development and demo tool | Constraint | DEC-081; Developer Guide | logged |
| R4 | No AI agent features in the product | Scope | SCP-OUT-16 | logged |
| R5 | Mock MuleSoft MCP server now, in SAPS-48 | Functional | DEC-082; SAPS-48 | logged |
| R6 | The contract of the MuleSoft MCP Tools is unknown as well as the API contract | Risk | RSK-01 (description) | logged |

### 7.1 Conflicts with existing items
| Existing item | Conflict | Proposed resolution |
|---|---|---|
| [DEC-004](../decision-log.md#dec-004), [CON-03](../../02-architecture/arc42/02-constraints.md), [SCP-IN-15](../scope.md) | "MuleSoft APIs or MCP Tools" without an order | DEC-080 fixes the channel of each operation; CON-03 and SCP-IN-15 link to it (scope version 0.15, no `[CR]`: the scope does not change) |
| [ADR-0001](../../02-architecture/adr/0001-isolate-extraction-and-erp-behind-ports.md) | Rejected mock services that invent the MuleSoft contract | The ports and the Dummy ERP Adapter stay. ADR-0014 adds the MCP adapter and the mock server as a development aid with a known risk; ADR-0001 is not superseded. |
| [ADR-0013](../../02-architecture/adr/0013-post-invoices-through-an-erp-posting-port.md) | Names "the MuleSoft API" for exactly-once posting | None: posting stays on the MuleSoft API (D1) |

### 7.2 ADR needs
- **ADR-0014 — Read ERP data through MuleSoft MCP Tools, post through the MuleSoft API.** At least two options: an MCP
  adapter behind the ERP Data Port and an HTTP adapter behind the ERP Posting Port, or one MuleSoft adapter with both
  clients. Covers the
  MCP client in the Background Worker (session reuse, output schema check, timeouts), the mock MCP server for
  development and CI, and the local Ollama agent as a development aid.

## 8. Action Items
| # | Action | Owner | Due | Status |
|---|---|---|---|---|
| A1 | Confirm or correct D1 – D3 and answer Q1 – Q8 | Product Owner (Customer) | TBD | done for D1 – D3 and Q6 – Q8; Q1 – Q5 open |
| A2 | Apply the decisions to the decision log, scope, CON-03 and RSK-01 once confirmed | Solution Architect (our company) | 2027-03-01 | done |
| A3 | ADR-0014 and the feature spec for SAPS-48 (mock MCP server, MCP adapter, local Ollama agent) | Solution Architect (our company) | after A2 | done: [ADR-0014](../../02-architecture/adr/0014-read-erp-data-through-mulesoft-mcp-tools.md) accepted, [SAPS-48](../../03-features/SAPS-48-mulesoft-erp-integration.md) spec approved |
| A4 | Ask the MuleSoft team of the customer for the list of MCP Tools and APIs with their schemas | Product Owner (Customer) | TBD | open |

## 9. Open Questions
| # | Question | Proposal (Solution Architect) | Owner | Due | Status |
|---|---|---|---|---|---|
| Q1 | Which MCP Tools and APIs will the MuleSoft team provide, with which input and output schemas, and when? | — | Product Owner (Customer) | TBD | open |
| Q2 | How does the system connect to the MuleSoft MCP server (transport, authentication: OAuth client credentials or other)? | Streamable HTTP with OAuth client credentials | Product Owner (Customer) | TBD | open |
| Q3 | Does each company have its own MuleSoft MCP server, endpoint or credentials (ERP data per company, [DEC-056](../decision-log.md#dec-056))? | — | Product Owner (Customer) | TBD | open |
| Q4 | Does the MuleSoft posting API accept an idempotency key and return the same ERP document number for the same key (ADR-0013)? | Yes, required | Product Owner (Customer) | TBD | open |
| Q5 | Do the read tools accept several PO numbers in one call? | Yes: one call per invoice, not one per PO | Product Owner (Customer) | TBD | open |
| Q6 | Where does the mock MCP server live: a service in the product repository (docker compose, CI) or throwaway code in `spikes/`? | In the repository (`tools/mock-mulesoft/`), started by docker compose and used by CI, because the MCP adapter is tested against it | Solution Architect (our company) | — | answered: yes → DEC-082 |
| Q7 | Does SAPS-48 include the MCP adapter of the Background Worker now, or only the mock server and the local agent? | Both: the mock server, the MCP adapter (read operations) behind a configuration value, the mock posting API and adapter, and the local agent; the Dummy ERP Adapter stays the default | Solution Architect (our company) | — | answered: yes → DEC-082 |
| Q8 | Which Ollama model and which MCP client does the local agent use? | A small Python agent (Ollama client and MCP client) in the repository, with a model that supports tool calling (for example Qwen 2.5 7B or Llama 3.1 8B); the model is a setting | Solution Architect (our company) | — | answered: yes → DEC-081 |
| Q9 | Until the "Posting failed" exception exists, what happens when the ERP rejects a posting (SAPS-48 spec Q2)? | The invoice stays in Posting, the error is logged, no retry; "Posting failed" becomes its own issue when the real rejection codes are known (DEC-064) | Product Owner (Customer) | — | answered: yes → [SAPS-48](../../03-features/SAPS-48-mulesoft-erp-integration.md) BR-09 |

## 10. Next Meeting
- On demand.

## 11. Customer Confirmation
| Field | Value |
|---|---|
| Summary sent on | not sent; the Product Owner reviews the minutes directly |
| Confirmed on | pending |
| Reference | this document |
| Corrections received | none |
