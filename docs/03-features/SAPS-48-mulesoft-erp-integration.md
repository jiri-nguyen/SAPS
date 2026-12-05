---
id: "SAPS-48"
title: "SAPS-48 — ERP integration through MuleSoft MCP Tools and API (mock MuleSoft)"
status: in-review            # draft | in-review | approved | deprecated
owner: "Claude Code (developer)"
reviewers: ["Solution Architect / Tech Lead (our company)"]
last_updated: 2027-03-01
related: [MTG-20270301-16, DEC-064, DEC-074, DEC-080, DEC-081, DEC-082, SCP-IN-09, SCP-IN-15, SCP-IN-17, SCP-OUT-16, CON-03, RSK-01, NFR-MAINT-001, NFR-SCAL-001, ADR-0001, ADR-0004, ADR-0013, ADR-0014, SAPS-19, SAPS-38, SAPS-49, SAPS-50, SAPS-51]
---

# SAPS-48 — ERP integration through MuleSoft MCP Tools and API (mock MuleSoft)

## 1. Summary
The SAPS Worker and the SAPS API get two new adapters:
- the **MuleSoft MCP ERP Adapter** reads purchase orders, goods receipt lines, purchasing info records and accounting
  values through MuleSoft MCP Tools;
- the **MuleSoft Posting Adapter** posts invoices through the MuleSoft API.

MuleSoft and the ERP do not exist yet ([DEC-082](../01-requirements/decision-log.md#dec-082)). A new **Mock MuleSoft**
container therefore serves invented MCP Tools and an invented posting API, from the same data as the Dummy ERP Adapter.
A **Local ERP Agent** lets a developer ask questions about the ERP data with an LLM running in Ollama, through the same
tools ([DEC-081](../01-requirements/decision-log.md#dec-081)). The architecture is
[ADR-0014](../02-architecture/adr/0014-read-erp-data-through-mulesoft-mcp-tools.md).

| Item | Value |
|---|---|
| Linear | [SAPS-48](https://linear.app/jiringuyen/issue/SAPS-48) |
| Use cases | None new; UC-02, UC-03 and UC-04 run with the new adapters ([§1](../02-architecture/arc42/01-introduction-and-goals.md#use-cases)) |
| Scope items | [SCP-IN-15](../01-requirements/scope.md#32-integrations), [SCP-IN-17](../01-requirements/scope.md#32-integrations), [SCP-IN-09](../01-requirements/scope.md#32-integrations); [SCP-OUT-16](../01-requirements/scope.md#4-out-of-scope) |
| Target release | TBD ([MTG-20270301](../01-requirements/meetings/2027-03-01-phase-2-kickoff.md) Q7) |

## 2. Requirements

### 2.1 Business Rules
| ID | Rule | Source |
|---|---|---|
| BR-01 | **One channel per operation.** Purchase orders, goods receipt lines, purchasing info records and accounting values are read through MuleSoft MCP Tools. Invoices are posted through the MuleSoft API. No fallback between the two channels. | DEC-080 |
| BR-02 | **No LLM in the product.** The adapters call the tools as a plain MCP client: fixed tool per port method, no tool selection at run time. | DEC-080, SCP-OUT-16 |
| BR-03 | **One call per operation per invoice.** Each read takes all PO numbers (or all vendor and material pairs) of the invoice in one tool call, as the ERP Data Port does today. Each port call opens a short MCP session (initialize, one tool call); the tool list with the output schemas is read once and cached. | NFR-SCAL-001, ADR-0014 |
| BR-04 | **Checked results.** A tool result must have `structuredContent` that validates against the tool's output schema. Otherwise, or on a tool error, a timeout, a transport error or `401`, the adapter raises `ErpUnavailableError`. | ADR-0014 |
| BR-05 | **ERP not reachable in the SAPS Worker.** The job fails and Dramatiq retries it with back-off. After the last retry of `process_invoice` the invoice gets EX1 (SAPS-38). A failed `rematch_invoice` leaves the invoice in Matching for the sweeper (SAPS-37). | ADR-0004, ADR-0014 |
| BR-06 | **ERP not reachable in the SAPS API.** `getAccountingValues`, and `updateInvoice` or `resolveInvoiceExceptions` when they check a GL account or cost center of a non-PO invoice, answer `503` problem+json. Nothing is saved. The Web App shows "The ERP cannot be reached. Try again in a few minutes." | ADR-0014, SAPS-50 |
| BR-07 | **Accounting values cache.** The MCP adapter keeps the accounting values of a company for `ACCOUNTING_VALUES_CACHE_SECONDS`. The lists change rarely and a user waits for them. | ADR-0014 |
| BR-08 | **Posting exactly once.** One `POST` per invoice with `Idempotency-Key: <invoice ID>`. The same key returns the same ERP document number. A timeout, a transport error or a `5xx` is retried by `post_invoice` (ADR-0013). | ADR-0013, DEC-080 |
| BR-09 | **Posting rejected.** A `422` from the posting API raises `PostingRejectedError`: the invoice stays in Posting, the error is logged, and the job is not retried. The sweeper re-sends it within its re-send limit. The "Posting failed" exception comes later as its own issue (Q2). | DEC-064 |
| BR-10 | **Mock MuleSoft.** It serves the four read tools and the posting API from the Dummy ERP fixtures of each demo company, so every demo sample (DS-xx) gives the same result as with the Dummy ERP Adapter. The document number is `MULE-` followed by a hash of the idempotency key. It has no write tool. | DEC-082, ADR-0014 |
| BR-11 | **Local ERP Agent.** It runs on the developer machine with an LLM in Ollama, connects only to the MCP Tools of the Mock MuleSoft, and answers questions about ERP data of one company. It is not deployed and not part of CI. | DEC-081 |
| BR-12 | **Defaults.** The code defaults stay `ERP_ADAPTER=dummy` and `ERP_POSTING_ADAPTER=mock`. The compose stack sets `mulesoft-mcp` and `mulesoft-api`, overridable in `.env`, so the local demo and the compose smoke test in CI run through the Mock MuleSoft. CI has no separate smoke run with the dummy adapters. | DEC-082, Q1, Q3 |

### 2.2 Affected NFRs
| NFR | How this feature is affected |
|---|---|
| [NFR-MAINT-001](../01-requirements/nfr.md#nfr-maint-001) | The MuleSoft adapters replace the dummy ones by configuration; matching and the workflow do not change. |
| [NFR-SCAL-001](../01-requirements/nfr.md#nfr-scal-001) | One tool call per operation per invoice (BR-03); the MCP session start adds a fixed cost per port call (at most three per invoice), measured in the smoke run log (§3.9). |

### 2.3 Out of Scope
- The connection to the real MuleSoft: real tool names, schemas, authentication, per-company endpoints
  ([MTG-20270301-16](../01-requirements/meetings/2027-03-01-mulesoft-mcp-tools.md) Q1 – Q5).
- The "Posting failed" exception for a posting the ERP rejects (Q2).
- Reading vendors: the ERP Data Port has no vendor method; the vendor comes with the purchase order.
- AI agent features in the product ([SCP-OUT-16](../01-requirements/scope.md#4-out-of-scope)).
- Write tools on the MCP server; the Local ERP Agent in docker compose or CI.

## 3. Design

### 3.1 Affected Building Blocks
| Container | Change | Description |
|---|---|---|
| SAPS Worker | modified | New MuleSoft MCP ERP Adapter (ERP Data Port) and MuleSoft Posting Adapter (ERP Posting Port), selected in the factories; `PostingRejectedError` not retried |
| SAPS API | modified | Uses the MuleSoft MCP ERP Adapter for the accounting values; maps `ErpUnavailableError` to `503` |
| SAPS Web App | modified | Shows the `503` message of BR-06 on the non-PO review |
| Mock MuleSoft | new | Python service in docker compose: MCP Tools at `/mcp` (Streamable HTTP), posting API under `/api`, port `8081` |
| Local ERP Agent | new (development tool) | Python script in `tools/erp-agent/`; Ollama on the host; not a container of the product |

### 3.2 Main Flow
Matching reads the ERP data through MCP Tools:
```mermaid
sequenceDiagram
    autonumber
    participant Broker as SAPS Message Broker
    participant Worker as SAPS Worker
    participant Mule as Mock MuleSoft
    participant DB as SAPS Database

    Broker->>Worker: process_invoice
    Worker->>DB: Extraction, duplicate check [SQL]
    Note over Worker,Mule: Each call opens a short MCP session over HTTP, the tool schemas are cached
    Worker->>Mule: tools/call get_purchase_orders (all PO numbers) [MCP]
    Mule-->>Worker: structuredContent, purchase orders
    opt Trade PO invoice
        Worker->>Mule: tools/call get_goods_receipt_lines [MCP]
        Worker->>Mule: tools/call get_purchasing_info_records [MCP]
    end
    alt Results valid
        Worker->>DB: Matching result, status Exception, Pending approval or Posting [SQL]
    else Tool error, invalid result or no answer
        Worker->>Worker: ErpUnavailableError, job retried with back-off
        Worker->>DB: After the last retry: EX1 [SQL]
    end
```

The invoice is posted through the API:
```mermaid
sequenceDiagram
    autonumber
    participant Broker as SAPS Message Broker
    participant Worker as SAPS Worker
    participant DB as SAPS Database
    participant Mule as Mock MuleSoft

    Broker->>Worker: post_invoice
    Worker->>DB: Lock invoice in Posting, read lines [SQL]
    Worker->>Mule: POST /api/v1/supplier-invoices, Idempotency-Key = invoice ID [HTTP]
    alt 201 or 200
        Mule-->>Worker: ERP document number
        Worker->>DB: Status Posted, document number, posted at [SQL]
    else Timeout, transport error or 5xx
        Worker->>Worker: Job retried, the same key gives the same document
    else 422 rejected
        Worker->>Worker: PostingRejectedError, logged, not retried
    end
```

A developer asks the Local ERP Agent:
```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer
    participant Agent as Local ERP Agent
    participant LLM as Ollama
    participant Mule as Mock MuleSoft

    Dev->>Agent: Question and company code
    Agent->>Mule: tools/list [MCP]
    loop At most 5 tool rounds
        Agent->>LLM: Question, tools, earlier results [HTTP]
        LLM-->>Agent: Tool call or final answer
        opt Tool call
            Agent->>Mule: tools/call [MCP]
            Mule-->>Agent: structuredContent
        end
    end
    Agent-->>Dev: Answer and the tool calls made
```

### 3.3 Edge Cases & Error Handling
| ID | Case | Expected behavior | Response / signal |
|---|---|---|---|
| EC-01 | A PO number is unknown in the ERP | Missing from the result, as today; matching raises its exception for an unknown PO | — |
| EC-02 | Mock MuleSoft is down during matching | BR-05 | log `erp_unavailable` |
| EC-03 | A tool result does not validate against its output schema, or a tool is missing from `tools/list` | BR-04, then BR-05 or BR-06 | log `erp_tool_invalid` with the tool name |
| EC-04 | Wrong or missing `MULESOFT_TOKEN` (`401`) | Treated as not reachable (BR-04) | log `erp_auth_failed` at error level |
| EC-05 | The accounting values cannot be read while a member confirms a non-PO review | BR-06; the review is not confirmed | `503` |
| EC-06 | The posting API posted, but the answer is lost (timeout) | The retry sends the same key and gets the same document number | log `posting_retried` |
| EC-07 | The posting API rejects the invoice (`422`) | BR-09 | log `posting_rejected` at error level |
| EC-08 | A company without ERP data in the mock | Empty results, as the Dummy ERP Adapter (SAPS-42 EC-03) | — |
| EC-09 | The Local ERP Agent is asked to post or change data | There is no such tool; the agent says it can only read | — |
| EC-10 | Ollama is not running, or the model is not pulled | The agent stops with a message naming `ollama serve` or `ollama pull <model>` | exit code 1 |

### 3.4 API Changes
| operationId | Method & path | Change | Breaking | Spec |
|---|---|---|---|---|
| getAccountingValues | `GET /v1/accounting-values` | modified: `503` ErpUnavailable | No | [saps-api.openapi.yaml](../02-architecture/api/saps-api.openapi.yaml) 0.14.0 |
| updateInvoice | `PATCH /v1/invoices/{invoiceId}` | modified: `503` ErpUnavailable | No | same |
| resolveInvoiceExceptions | `POST /v1/invoices/{invoiceId}/resolution` | modified: `503` ErpUnavailable | No | same |

The invented MuleSoft contracts are new files, replaced when the real ones arrive:

| File | Content |
|---|---|
| `docs/02-architecture/api/mock-mulesoft.mcp-tools.yaml` | The four MCP Tools with input and output JSON Schemas |
| `docs/02-architecture/api/mock-mulesoft.openapi.yaml` | `postSupplierInvoice`: `POST /api/v1/supplier-invoices` |

MCP Tools (decimals as strings, dates `YYYY-MM-DD`):

| Tool | Input | Output (`structuredContent`) |
|---|---|---|
| `get_purchase_orders` | `companyCode`, `poNumbers` (1 – 50) | `purchaseOrders`: PO number, vendor code, currency, status (`OPEN`, `CLOSED`), PO date, lines (line number, description, ordered quantity, unit price, material number) |
| `get_goods_receipt_lines` | `companyCode`, `poNumbers` (1 – 50) | `goodsReceiptLines`: GR number, PO number, PO line number, received quantity, DO number |
| `get_purchasing_info_records` | `companyCode`, `items`: vendor code and material number (1 – 100) | `purchasingInfoRecords`: vendor code, material number, unit price, valid from, valid to |
| `get_accounting_values` | `companyCode` | `glAccounts`, `costCenters`: code, name |

`postSupplierInvoice`: header `Idempotency-Key`, bearer token; body with the fields of the `PostingRequest` (company
code, vendor, invoice number and date, currency, amounts, lines with PO, PO line, DO number, GL account, cost center).
Answers `201` (new) or `200` (same key again) with `documentNumber`, `401`, `422` problem+json.

### 3.5 Event Changes
None.

### 3.6 Data Model Changes
None.

### 3.7 Security & Permissions
- Roles: no change. The `503` of BR-06 is answered after the existing role checks.
- Credentials: `MULESOFT_TOKEN` from `.env`, never in the repository. The Mock MuleSoft checks it on `/mcp` and `/api`.
- The Local ERP Agent sends ERP data only to the local Ollama (DEC-081). It has no tool that writes.
- Audit: no new invoice events; the logs of §3.9.

### 3.8 Configuration & Feature Flags
| Key | Purpose | Default | Per environment |
|---|---|---|---|
| `ERP_ADAPTER` | ERP Data Port adapter: `dummy` or `mulesoft-mcp` | `dummy` | compose and CI smoke: `${ERP_ADAPTER:-mulesoft-mcp}` |
| `ERP_POSTING_ADAPTER` | ERP Posting Port adapter: `mock` or `mulesoft-api` | `mock` | compose and CI smoke: `${ERP_POSTING_ADAPTER:-mulesoft-api}` |
| `MULESOFT_MCP_URL` | MCP endpoint | — (required for `mulesoft-mcp`) | compose: `http://mock-mulesoft:8081/mcp` |
| `MULESOFT_API_URL` | Base URL of the posting API | — (required for `mulesoft-api`) | compose: `http://mock-mulesoft:8081/api` |
| `MULESOFT_TOKEN` | Bearer token for both channels | — | compose: `${MULESOFT_TOKEN:-mulesoft-local}` for the SAPS API, the SAPS Worker and the Mock MuleSoft |
| `MULESOFT_TIMEOUT_SECONDS` | Timeout of one tool call or posting request | `10` | — |
| `ACCOUNTING_VALUES_CACHE_SECONDS` | BR-07 | `300` | — |
| `OLLAMA_HOST`, `OLLAMA_MODEL`, `ERP_AGENT_MCP_URL` | Local ERP Agent | `http://localhost:11434`, `qwen2.5:7b`, `http://localhost:8081/mcp` | developer machine only |

The worker start-up (`load_adapters`) fails when a MuleSoft adapter is selected without its URL or token.

### 3.9 Observability
- Logs: `erp_tool_called` (tool, company, duration in ms, item count), `erp_unavailable`, `erp_tool_invalid`,
  `erp_auth_failed`, `posting_sent`, `posting_retried`, `posting_rejected`.
- Metrics: none new in Phase 2.
- Alerts: none (the project has no monitoring and alerting spec yet).

## 4. Rollout & Rollback
1. Contract 0.14.0 and the two mock contracts.
2. Mock MuleSoft image and compose service (health check on `/health`).
3. Adapters, factories and error mapping; `mcp` added to the backend dependencies.
4. Web App message for `503`.
5. Compose: `mock-mulesoft` service; the SAPS API and SAPS Worker depend on it and use the MuleSoft adapters. CI smoke runs on that stack.
6. Local ERP Agent and Developer Guide.

**Rollback:** set `ERP_ADAPTER=dummy` and `ERP_POSTING_ADAPTER=mock`. No data migration. Invoices posted through the
mock API keep their `MULE-…` document numbers.

## 5. Test Scenarios
| ID | Scenario | Level | Covers |
|---|---|---|---|
| TS-01 | Each port method of the MCP adapter maps the tool result to the domain types (fake MCP session); the tool list is read once | Unit | BR-01, BR-03 |
| TS-02 | A tool error, a schema mismatch, a missing tool, a timeout and `401` raise `ErpUnavailableError` | Unit | BR-04, EC-03, EC-04 |
| TS-03 | The accounting values are read once per company within the cache time | Unit | BR-07 |
| TS-04 | Posting adapter: `201`, `200` on the same key, `5xx` and timeout raise a retryable error, `422` raises `PostingRejectedError` | Unit | BR-08, BR-09 |
| TS-05 | Both adapters against the Mock MuleSoft running in the test process: every tool, unknown PO, company without data, same document number for the same key | Integration | BR-08, BR-10, EC-01, EC-08 |
| TS-06 | The mock answers equal the Dummy ERP Adapter for every demo company and every fixture PO | Integration | BR-10 |
| TS-07 | `process_invoice` with the ERP down: retries, then EX1; `rematch_invoice` leaves the invoice in Matching | Integration | BR-05, EC-02 |
| TS-08 | `post_invoice` with `PostingRejectedError`: the invoice stays in Posting, no retry | Integration | BR-09, EC-07 |
| TS-09 | `getAccountingValues` and the confirmation of a non-PO review answer `503` when the ERP is down; nothing is saved | Integration | BR-06, EC-05 |
| TS-10 | The Web App shows the BR-06 message on `503` | Unit (Vitest) | BR-06 |
| TS-11 | Compose smoke in CI with `mulesoft-mcp` and `mulesoft-api`: all existing steps pass; posted invoices carry `MULE-` numbers | E2E | BR-10, BR-12 |
| TS-12 | Local ERP Agent: the tool list becomes Ollama tool definitions; the loop stops after 5 rounds; a fake LLM drives one tool call | Unit | BR-11 |
| TS-13 | Manual: with Ollama, ask "Which goods receipts exist for the PO of DS-26?" and get the GR and DO numbers | Manual | BR-11 |
| TS-14 | Import-linter: only the MCP adapter imports the `mcp` SDK; the application layer imports only the ports | Architecture | ADR-0014 |

## 6. Decisions
| Decision | Rationale | ADR |
|---|---|---|
| One adapter per port; Mock MuleSoft container | One channel per port; real protocols before MuleSoft exists | [ADR-0014](../02-architecture/adr/0014-read-erp-data-through-mulesoft-mcp-tools.md) |
| The Mock MuleSoft reuses the code of the Dummy ERP Adapter to load the fixtures | Same data in both paths (TS-06); no second fixture parser | — |
| One mock container for the MCP Tools and the posting API | MuleSoft is one external system; one service to start | — |
| Rename the external system "MuleSoft APIs" to "MuleSoft" in the glossary, §3 and the C4 diagrams | It offers MCP Tools and APIs (DEC-080) | — |
| Default model `qwen2.5:7b` for the Local ERP Agent | Supports tool calling and runs on a laptop with about 8 GB free memory; any Ollama model with tool calling can be set | — |

## 7. Open Questions
| # | Question | Proposal | Asked to | Due | Status |
|---|---|---|---|---|---|
| Q1 | Which adapters does the local compose stack use? | `mulesoft-mcp` and `mulesoft-api`, set in `compose.yaml` as `MAIL_ADAPTER: imap` is, so the demo runs the same path as the CI smoke. `.env` can override them (`${ERP_ADAPTER:-mulesoft-mcp}`). The code defaults stay `dummy` and `mock` (unit tests, runs without compose). | Solution Architect (our company) | — | answered: yes → BR-12 |
| Q2 | Until the "Posting failed" exception exists, what happens when the ERP rejects a posting? | BR-09: the invoice stays in Posting, the error is logged, no retry. "Posting failed" becomes its own issue when the real rejection codes are known (DEC-064). The mock never rejects. | Product Owner (Customer) | — | answered: yes → BR-09 ([MTG-20270301-16](../01-requirements/meetings/2027-03-01-mulesoft-mcp-tools.md) Q9) |
| Q3 | Should the CI smoke also keep a run with the dummy adapters? | No: one smoke run with the MuleSoft adapters. The dummy adapters stay covered by the existing unit and integration tests. | Solution Architect (our company) | — | answered: yes → BR-12 |

The questions to the Product Owner about the real MuleSoft stay in
[MTG-20270301-16](../01-requirements/meetings/2027-03-01-mulesoft-mcp-tools.md) Q1 – Q5; they do not block this issue.

## 8. Documentation Checklist
- [ ] API spec updated: `saps-api.openapi.yaml` 0.14.0, `mock-mulesoft.mcp-tools.yaml`, `mock-mulesoft.openapi.yaml`
- [ ] Glossary: MuleSoft (renamed), MCP Tool, Mock MuleSoft, MuleSoft MCP ERP Adapter, MuleSoft Posting Adapter, Local ERP Agent
- [ ] C4 L1 and L2: MuleSoft renamed; Mock MuleSoft container (L2); arc42 §3 interface table
- [ ] arc42 §5: the new adapters
- [ ] Developer Guide: Mock MuleSoft, adapter settings, Local ERP Agent with Ollama
- [ ] Test strategy: CI smoke with the MuleSoft adapters
- [ ] Notes in SAPS-49 (posting adapter) and SAPS-50 (`503` on the review)
- [ ] Monitoring alert and runbook entry: not needed (no Phase 2 alerts)
- [ ] Release notes entry: not needed (no release in Phase 2 yet)
